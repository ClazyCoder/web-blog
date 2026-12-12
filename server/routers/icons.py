"""Manage the icon library and serve only artwork visible to the caller."""
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Path, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from auth import get_current_user, get_current_user_optional
from db.session import get_db
from models.icon import Icon
from models.post import Post
from rate_limit import limiter
from services.icon_storage import read_icon
from services.post_visuals import (
    MAX_ICON_BYTES, create_icon, delete_icon, list_icons, rename_icon,
)

router = APIRouter(prefix="/api/icons", tags=["icons"])
IconId = Annotated[int, Path(ge=1, le=2**31 - 1)]
Database = Annotated[AsyncSession, Depends(get_db)]
Admin = Annotated[dict, Depends(get_current_user)]


class IconName(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str


class IconInfo(BaseModel):
    id: int
    name: str
    url: str
    mime_type: str
    usage_count: int


@router.get("", response_model=list[IconInfo])
@limiter.limit("60/minute")
async def get_icons(request: Request, db: Database, user: Admin):
    return await list_icons(db)


@router.post("", status_code=201, response_model=IconInfo)
@limiter.limit("20/minute")
async def upload_icon(request: Request, db: Database, user: Admin, file: UploadFile,
                      name: Annotated[str, Form()]):
    data = await file.read(MAX_ICON_BYTES + 1)
    if len(data) > MAX_ICON_BYTES:
        raise HTTPException(413, "아이콘 파일은 2 MiB 이하여야 합니다.")
    icon = await create_icon(db, name, data)
    result = (await list_icons(db, icon_id=icon.id))[0]
    await db.commit()
    return result


@router.patch("/{icon_id}", response_model=IconInfo)
@limiter.limit("30/minute")
async def change_icon_name(request: Request, icon_id: IconId, body: IconName, db: Database, user: Admin):
    await rename_icon(db, icon_id, body.name)
    result = (await list_icons(db, icon_id=icon_id))[0]
    await db.commit()
    return result


@router.delete("/{icon_id}", status_code=204)
@limiter.limit("30/minute")
async def remove_icon(request: Request, icon_id: IconId, db: Database, user: Admin):
    await delete_icon(db, icon_id)
    await db.commit()


@router.api_route("/{icon_id}/file", methods=["GET", "HEAD"])
@limiter.limit("180/minute")
async def get_icon_file(request: Request, icon_id: IconId, db: Database,
                        user: dict | None = Depends(get_current_user_optional)):
    stmt = select(Icon).where(Icon.id == icon_id)
    if not user:
        public_usage = select(Post.id).where(
            Post.thumbnail_source == f"icon:{icon_id}", *Post.public_conditions(),
        )
        stmt = stmt.where(public_usage.exists())
    icon = await db.scalar(stmt)
    if icon is None:
        raise HTTPException(404, "아이콘을 찾을 수 없습니다.")
    try:
        data = await run_in_threadpool(read_icon, icon.storage_key, icon.sha256)
    except (OSError, ValueError):
        raise HTTPException(404, "아이콘 파일을 확인할 수 없습니다.") from None
    return Response(data, media_type=icon.mime_type, headers={
        "Content-Security-Policy": "default-src 'none'; sandbox; frame-ancestors 'none'",
        "X-Content-Type-Options": "nosniff",
        "Cross-Origin-Resource-Policy": "same-site",
    })
