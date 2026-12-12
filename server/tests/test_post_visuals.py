"""Exercise the public and authenticated post/icon contracts against isolated SQLite."""
from io import BytesIO
from importlib import import_module
from xml.etree import ElementTree as ET

from alembic.migration import MigrationContext
from alembic.operations import Operations
from PIL import Image
import pytest
from sqlalchemy import create_engine, inspect

from services.icon_files import MAX_ICON_BYTES, prepare_icon
from services.post_visuals import BUILTIN_ICONS, replace_thumbnail_reference

SVG = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" shape-rendering="crispEdges">'
       b'<g transform="translate(2 3)" fill="#20a"><path d="M0 1 L3 4 Z"/></g></svg>')


def upload(api, data=SVG, name="  고양이  "):
    return api.post("/api/icons", headers=api.admin_headers, data={"name": name},
                    files={"file": ("icon.svg", data, "image/svg+xml")})


def edit(api, post_id=1, **fields):
    return api.put(f"/api/posts/{post_id}", headers=api.admin_headers, json=fields)


def test_migration_keeps_existing_posts_on_auto_and_downgrades():
    revision = import_module("blog.versions.982bf9107dce_post_visuals")
    with create_engine("sqlite://").begin() as db:
        db.exec_driver_sql("CREATE TABLE posts(id INTEGER PRIMARY KEY)")
        db.exec_driver_sql("INSERT INTO posts(id) VALUES (1)")
        with Operations.context(MigrationContext.configure(db)):
            revision.upgrade()
            assert db.exec_driver_sql("SELECT id, thumbnail_source FROM posts").one() == (1, None)
            assert inspect(db).has_table("icons")
            revision.downgrade()
            assert not inspect(db).has_table("icons")
            assert db.exec_driver_sql("SELECT * FROM posts").one() == (1,)


def test_icon_library_visibility_and_reference_lifetime(api):
    assert api.get("/api/icons").status_code == 401
    assert api.post("/api/icons", data={"name": "cat"}, files={"file": ("cat.svg", SVG)}).status_code == 401
    result = upload(api)
    assert result.status_code == 201, result.text
    icon = result.json()
    assert icon == {"id": 1, "name": "고양이", "url": "/api/icons/1/file",
                    "mime_type": "image/svg+xml", "usage_count": 0}
    assert api.get(icon["url"]).status_code == 404
    file = api.get(icon["url"], headers=api.admin_headers)
    assert file.headers["content-type"] == "image/svg+xml"
    assert file.headers["x-content-type-options"] == "nosniff"
    assert file.headers["cache-control"] == "private, no-store"
    assert file.headers["cross-origin-resource-policy"] == "same-site"
    assert "sandbox" in file.headers["content-security-policy"]
    assert ET.fromstring(file.content).tag == "{http://www.w3.org/2000/svg}svg"
    assert prepare_icon(file.content) == (file.content, "image/svg+xml")
    assert api.patch("/api/icons/1", json={"name": "cat"}).status_code == 401
    assert api.delete("/api/icons/1").status_code == 401
    assert edit(api, 2, thumbnail_source="icon:1").status_code == 200
    assert api.get(icon["url"]).status_code == 404
    assert api.delete("/api/icons/1", headers=api.admin_headers).status_code == 409
    assert edit(api, thumbnail_source="icon:1").json()["thumbnail"] == icon["url"]
    assert api.get(icon["url"]).content == file.content
    assert api.get("/api/posts").json()["items"][0]["thumbnail_source"] == "icon:1"
    assert api.get("/api/posts/slug/post-1").json()["thumbnail"] == icon["url"]
    assert icon["url"] in api.get("/og/board/1", headers={"User-Agent": "Twitterbot"}).text
    renamed = api.patch("/api/icons/1", json={"name": "  cat "}, headers=api.admin_headers)
    assert renamed.json() == {**icon, "name": "cat", "usage_count": 2}
    assert api.get("/api/icons", headers=api.admin_headers).json() == [renamed.json()]
    assert edit(api, is_secret=True).status_code == 200
    assert api.get(icon["url"]).status_code == 404
    assert edit(api, thumbnail_source=None).json()["thumbnail"].endswith("/uploads/images/1.png")
    assert api.delete("/api/posts/2", headers=api.admin_headers).status_code == 204
    assert api.delete("/api/icons/1", headers=api.admin_headers).status_code == 204
    assert api.get(icon["url"], headers=api.admin_headers).status_code == 404
    assert api.get("/api/icons", headers=api.admin_headers).json() == []
    assert edit(api, thumbnail_source="icon:1").status_code == 422


def test_post_choice_updates_auto_fallback_and_explicit_clear(api):
    existing = api.get("/api/posts/1").json()
    assert existing["thumbnail_source"] is None
    assert existing["thumbnail"].endswith("/uploads/images/1.png")
    for name in BUILTIN_ICONS:
        result = edit(api, thumbnail_source=f"builtin:{name}")
        assert result.status_code == 200, result.text
        assert result.json()["thumbnail"] is None
        assert result.json()["thumbnail_source"] == f"builtin:{name}"
    assert edit(api, title="수정된 글").json()["thumbnail_source"] == "builtin:cat"
    assert edit(api, thumbnail_source=None).json()["thumbnail"] == existing["thumbnail"]
    image = "/uploads/images/5.png"
    body = f'![원본](/uploads/images/1.png)\n\n![표지](<{image}> "title")'
    selected = edit(api, content=body, thumbnail_source="image:" + image)
    assert selected.status_code == 200, selected.text
    assert selected.json()["thumbnail"] == image
    assert api.get("/api/posts/1").json()["thumbnail_source"] == "image:" + image
    absolute = body.replace(f"<{image}>", f"https://testserver{image}")
    assert edit(api, content=absolute).json()["thumbnail_source"] == "image:" + image
    removed = edit(api, content="![원본](/uploads/images/1.png)").json()
    assert removed["thumbnail_source"] is None
    assert removed["thumbnail"] == existing["thumbnail"]


def test_creation_and_deleting_selected_attachment(api):
    api.sessions.configure(autoflush=False)  # Mirror the production session factory.
    result = api.post("/api/posts", headers=api.admin_headers, json={
        "title": "선택한 이미지", "status": "published",
        "content": '<img src="/uploads/images/5.png">',
        "thumbnail_source": "image:/uploads/images/5.png",
    })
    assert result.status_code == 201, result.text
    post = result.json()
    assert post["thumbnail"] == "/uploads/images/5.png"
    assert post["thumbnail_source"] == "image:/uploads/images/5.png"
    assert api.delete("/api/upload/image/5.png", headers=api.admin_headers).status_code == 200
    post = api.get(f"/api/posts/{post['id']}").json()
    assert post["thumbnail_source"] is None and post["thumbnail"] is None


def test_external_image_requires_visible_body_image_and_keeps_query(api):
    url = "https://example.org/한글(2).gif?a=42&b=2"
    source = "image:" + url
    for body in (f"![도식]({url})", f'<img src="{url}">', f'![alt](<{url}> "도식")'):
        response = edit(api, content=body, thumbnail_source=source)
        assert response.status_code == 200, response.text
        assert response.json()["thumbnail"] == url
    for body in (f"[링크]({url})", f"    ![예시]({url})", "이미지 없음"):
        assert edit(api, content=body, thumbnail_source=source).status_code == 422
    assert api.get("/api/posts/1").json()["thumbnail_source"] == source
    assert edit(api, content="이미지 제거").json()["thumbnail_source"] is None


def test_reference_images_link_uploads_only_when_rendered(api):
    image = "/uploads/images/5.png"
    source = "image:" + image
    definition = f'[photo]: <{image}> "표지"'
    for reference in ("![표지][PHOTO]", "![photo][]", "![photo]"):
        body = f"{reference}\n\n{definition}"
        response = edit(api, content=body, thumbnail_source=source)
        assert response.status_code == 200, response.text
        assert response.json()["thumbnail"] == image
        assert api.get(image).status_code == 200
    for reference in ("[링크][photo]", "    ![예시][photo]", "![예시][unknown]"):
        body = f"{reference}\n\n{definition}"
        assert edit(api, content=body, thumbnail_source=source).status_code == 422
    removed = edit(api, content=definition)
    assert removed.json()["thumbnail_source"] is None
    assert api.get(image).status_code == 404


def test_reference_definition_keeps_first_external_destination(api):
    image = "https://example.org/photo(2).jpg?w=20&h=30"
    body = f"![이미지][photo]\n\n[photo]:\n  <{image}>\n[photo]: /uploads/images/5.png"
    selected = edit(api, content=body, thumbnail_source="image:" + image)
    assert selected.status_code == 200, selected.text
    assert selected.json()["thumbnail"] == image
    assert api.get("/uploads/images/5.png").status_code == 404


def test_invalid_sources_and_missing_images_rollback(api):
    for source in ("", "builtin:unknown", "icon:0", "icon:-1", "icon:2147483648",
                   "icon:123", "image:javascript:alert(1)", "image://example.org/x",
                   "image:https://admin@example.org/a", "image:/hidden.png",
                   "image:/uploads/images/6.png", "image:/uploads/images/missing.png"):
        data = {"thumbnail_source": source, "content": f"![예시]({source.removeprefix('image:')})"}
        assert edit(api, **data).status_code == 422, source
    assert api.get("/api/posts/1").json()["content"] == "body-1"
    assert api.get("/uploads/images/1.png").status_code == 200
    invalid = api.post("/api/posts", headers=api.admin_headers, json={
        "title": "선택 오류", "status": "published", "content": "![표지](/uploads/images/5.png)",
        "thumbnail_source": "icon:123",
    })
    assert invalid.status_code == 422
    assert api.get("/api/posts").json()["total"] == 1
    assert api.get("/uploads/images/5.png").status_code == 404


def test_local_replacement_preserves_other_icon_and_external_sources():
    sources = [None, "icon:1", "builtin:cat", "image:https://example.org/uploads/images/1.png"]
    for source in sources:
        assert replace_thumbnail_reference(source, "images/1.png") == source
    local = "image:/uploads/images/1.png?v=1#detail"
    assert replace_thumbnail_reference(local, "images/1.png", "images/2.png") == local.replace("1.png", "2.png")


@pytest.mark.parametrize("data", [
    b"", b"fake image", b"<html/>", b"<svg/>",
    b'<!DOCTYPE svg [<!ENTITY a "x">]><svg><path d="&a;"/></svg>',
    b'<svg><script>alert(1)</script><path/></svg>',
    b'<svg onload="x()"><path/></svg>',
    b'<svg><image href="https://example.org/track"/></svg>',
    b'<svg><path fill="url(https://example.org/pattern)"/></svg>',
    b'<svg><path style="stroke: red"/></svg>',
    b'<svg><foreignObject><div/></foreignObject></svg>',
    b'<svg><path xmlns="https://example.org/ns"/></svg>',
    b'<svg>' + 18 * b"<g>" + b"<path/>" + 18 * b"</g>" + b"</svg>",
    b'<svg>' + 1024 * b"<path/>" + b"</svg>",
])
def test_only_static_svg_geometry_allowed(data):
    with pytest.raises(ValueError):
        prepare_icon(data)


def test_invalid_file_limits_and_names_leave_empty_library(api):
    assert upload(api, data=b"bad").status_code == 422
    assert upload(api, data=b"x" * (MAX_ICON_BYTES + 1)).status_code == 413
    for name in ("  ", "x" * 81, "x\ny"):
        assert upload(api, name=name).status_code == 422
    too_wide = BytesIO()
    Image.new("RGB", (2049, 2)).save(too_wide, format="PNG")
    assert upload(api, data=too_wide.getvalue()).status_code == 422
    assert api.get("/api/icons", headers=api.admin_headers).json() == []


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP", "GIF"])
def test_static_icons_are_reencoded_without_trailing_data(fmt):
    buf = BytesIO()
    Image.new("RGB", (8, 8), "blue").save(buf, format=fmt)
    normalized, mime = prepare_icon(buf.getvalue() + b"<script/>")
    assert mime == ("image/gif" if fmt == "GIF" else "image/png")
    assert b"<script" not in normalized
    Image.open(BytesIO(normalized)).verify()


def test_animated_gif_keeps_frames_and_timing(api):
    buf = BytesIO()
    frames = [Image.new("RGB", (8, 8), color) for color in ("red", "blue")]
    frames[0].save(buf, format="GIF", append_images=frames[1:], save_all=True, duration=[50, 80], loop=0)
    icon = upload(api, data=buf.getvalue()).json()
    assert icon["mime_type"] == "image/gif"
    response = api.get(icon["url"], headers=api.admin_headers)
    with Image.open(BytesIO(response.content)) as gif:
        assert gif.n_frames == 2 and gif.info["loop"] == 0
        assert gif.info["duration"] == 50
        gif.seek(1)
        assert gif.info["duration"] == 80


def test_gif_frame_limit_applies_to_small_files():
    buf = BytesIO()
    frames = [Image.new("RGB", (8, 8), color) for color in ("red", "blue")]
    frames[0].save(buf, format="GIF", append_images=frames[1::-1] * 60, save_all=True, duration=50)
    with pytest.raises(ValueError):
        prepare_icon(buf.getvalue())
