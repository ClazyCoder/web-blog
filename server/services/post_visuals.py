"""Shared post artwork rules. Callers own the surrounding REST or MCP transaction."""
import hashlib
from html.parser import HTMLParser
import os
import re
from urllib.parse import unquote, urlsplit, urlunsplit

from fastapi import HTTPException
from markdown_it import MarkdownIt
from sqlalchemy import String, cast, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from models.icon import Icon, icon_url
from models.image import Image
from models.post import Post
from services.icon_files import MAX_ICON_BYTES, prepare_icon
from services.icon_storage import write_icon, read_icon, track_icon_file

BUILTIN_ICONS = ("server", "monitor", "kubernetes", "camera", "chip", "bot", "cat")
MAX_ICON_NAME = 80
_UPLOAD = re.compile(r"/uploads/(images/[A-Za-z0-9_.-]+)")


class _ImageMarkdown(MarkdownIt):
    def normalizeLink(self, url: str) -> str:
        # Compare with the editor's decoded URL before Markdown rendering percent-encodes it.
        return url


_MARKDOWN = _ImageMarkdown("commonmark")


class _InlineImages(HTMLParser):
    def __init__(self, urls: list[str]):
        super().__init__()
        self.urls = urls

    def handle_starttag(self, tag, attrs):
        if tag == "img" and (src := dict(attrs).get("src")):
            self.urls.append(src)


def _body_images(content: str) -> list[str]:
    """Use rendered images, including resolved references, never unused definitions."""
    urls = []
    for block in _MARKDOWN.parse(content):
        for node in block.children or [block]:
            if node.type == "image":
                urls.append(node.attrGet("src"))
            elif node.type in ("html_inline", "html_block"):
                _InlineImages(urls).feed(node.content)
    return urls


def extract_image_urls(content: str) -> list[str]:
    """Keep existing attachments linked even in legacy, non-CommonMark documents."""
    if not content or ("![" not in content and "<img" not in content.lower()):
        return []
    urls = re.findall(r'!\[.*?\]\(\s*<?([^\s>]+?)>?(?:\s+["\'][^\n]*?["\'])?\s*\)', content)

    _InlineImages(urls).feed(content)
    return list(dict.fromkeys([*urls, *_body_images(content)]))


def extract_storage_keys_from_urls(urls: list[str]) -> list[str]:
    keys = []
    allowed_hosts = {urlsplit(base).netloc for base in (
        os.getenv("SITE_URL", ""), os.getenv("BASE_URL", "http://localhost:8000"),
    ) if base}
    for url in urls:
        try:
            parsed = urlsplit(url)
        except ValueError:
            continue
        if parsed.netloc and parsed.netloc not in allowed_hosts:
            continue
        match = _UPLOAD.fullmatch(unquote(parsed.path))
        if match:
            keys.append(match.group(1))
    return keys


def validate_thumbnail_source(source: str | None) -> str | None:
    if source is None:
        return None
    kind, _, value = source.partition(":")
    if kind == "builtin" and value in BUILTIN_ICONS:
        return source
    if kind == "icon" and re.fullmatch(r"[1-9][0-9]{0,9}", value) and int(value) <= 2**31 - 1:
        return source
    if kind == "image" and 0 < len(value) <= 2048 and not re.search(r"""[\s\x00-\x1f\x7f<>"'\\]""", value):
        parsed = urlsplit(value)
        if _UPLOAD.fullmatch(parsed.path) and value.startswith("/uploads/"):
            return source
        if (value.startswith(("http://", "https://")) and parsed.hostname
                and parsed.username is None and parsed.port != 0):
            return source
    raise ValueError("올바른 대표 이미지 또는 아이콘을 선택해 주세요.")


async def resolve_thumbnail_source(db: AsyncSession, source: str | None, content: str, *,
                                   implicit: bool = False, post_id: int | None = None,
                                   require_linked: bool = False) -> str | None:
    """Validate a choice in the same transaction that saves or approves the post."""
    try:
        validate_thumbnail_source(source)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    if not source or source.startswith("builtin:"):
        return source
    kind, value = source.split(":", 1)
    if kind == "icon":
        # Serialize choosing and deleting the same icon, including draft assignments.
        icon = await db.scalar(select(Icon).where(Icon.id == int(value)).with_for_update())
        if icon is None:
            raise HTTPException(422, "선택한 아이콘을 찾을 수 없습니다.")
        try:
            await run_in_threadpool(read_icon, icon.storage_key, icon.sha256)
        except (OSError, ValueError):
            raise HTTPException(422, "선택한 아이콘 파일을 확인할 수 없습니다.") from None
        return source

    urls = _body_images(content)
    keys = extract_storage_keys_from_urls([value])
    if keys:
        if keys[0] in extract_storage_keys_from_urls(urls):
            image = await db.scalar(select(Image).where(
                Image.storage_key == keys[0], Image.deleted_at.is_(None),
            ).with_for_update())
            if image is not None:
                if image.post_id == post_id and not image.is_temporary:
                    return source
                # MCP validates new attachments before creating/updating the post.
                if not require_linked and image.post_id is None:
                    return source
    elif value in urls:
        return source
    if implicit:
        return None
    raise HTTPException(422, "본문에 포함된 사용 가능한 이미지를 선택해 주세요.")


def replace_thumbnail_reference(source: str | None, old_key: str, new_key: str | None = None) -> str | None:
    """Keep a local selection in sync when its attachment is replaced or removed."""
    if not source or not source.startswith("image:"):
        return source
    url = source.removeprefix("image:")
    if extract_storage_keys_from_urls([url]) != [old_key]:
        return source
    if new_key is None:
        return None
    parts = urlsplit(url)
    return "image:" + urlunsplit(parts._replace(path="/uploads/" + new_key))


def validate_icon_name(name: str) -> str:
    name = name.strip()
    if not 1 <= len(name) <= MAX_ICON_NAME or not name.isprintable():
        raise ValueError("아이콘 이름은 1자 이상 80자 이하로 입력해 주세요.")
    return name


async def create_icon(db: AsyncSession, name: str, data: bytes) -> Icon:
    try:
        name = validate_icon_name(name)
        normalized, mime = await run_in_threadpool(prepare_icon, data)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    try:
        key = await run_in_threadpool(write_icon, normalized, mime)
    except (OSError, ValueError):
        raise HTTPException(503, "아이콘 저장소에 파일을 저장할 수 없습니다.") from None
    icon = Icon(name=name, mime_type=mime, storage_key=key, sha256=hashlib.sha256(normalized).hexdigest())
    db.add(icon)
    track_icon_file(db, key, created=True)
    await db.flush()
    return icon


async def _locked_icon(db: AsyncSession, icon_id: int) -> Icon:
    icon = await db.scalar(select(Icon).where(Icon.id == icon_id).with_for_update())
    if icon is None:
        raise HTTPException(404, "아이콘을 찾을 수 없습니다.")
    return icon


async def rename_icon(db: AsyncSession, icon_id: int, name: str) -> Icon:
    icon = await _locked_icon(db, icon_id)
    try:
        icon.name = validate_icon_name(name)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    await db.flush()
    return icon


async def delete_icon(db: AsyncSession, icon_id: int) -> None:
    icon = await _locked_icon(db, icon_id)
    use = select(Post.id).where(Post.thumbnail_source == f"icon:{icon_id}", Post.deleted_at.is_(None))
    if await db.scalar(use.limit(1)) is not None:
        raise HTTPException(409, "게시글에서 사용 중인 아이콘은 삭제할 수 없습니다.")
    await db.delete(icon)
    track_icon_file(db, icon.storage_key, created=False)
    await db.flush()


async def list_icons(db: AsyncSession, *, icon_id: int | None = None) -> list[dict]:
    query = (
        select(Icon.id, Icon.name, Icon.mime_type, func.count(Post.id).label("usage_count"))
        .outerjoin(Post, (Post.thumbnail_source == literal("icon:") + cast(Icon.id, String))
                   & Post.deleted_at.is_(None))
        .group_by(Icon.id, Icon.name, Icon.mime_type)
        .order_by(Icon.id.desc())
    )
    if icon_id is not None:
        query = query.where(Icon.id == icon_id)
    return [dict(row, url=icon_url(row["id"])) for row in (await db.execute(query)).mappings()]
