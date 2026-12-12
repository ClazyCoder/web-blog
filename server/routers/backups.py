"""Authenticated management of portable blog backups."""

import asyncio
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from filelock import Timeout
from starlette.background import BackgroundTask

from auth import get_current_user
from rate_limit import limiter
from services import backup_archive as archive
from services.backups import BackupManager, Overview, Schedule

router = APIRouter(prefix="/api/backups", tags=["backups"], dependencies=[Depends(get_current_user)])


def get_manager(request: Request) -> BackupManager:
    return request.app.state.backups


Manager = Annotated[BackupManager, Depends(get_manager)]


@contextmanager
def backup_errors():
    try:
        yield
    except Timeout:
        raise HTTPException(409, "백업 작업이 진행 중입니다. 완료 후 다시 시도해 주세요.") from None
    except FileNotFoundError:
        raise HTTPException(404, "스냅샷을 찾을 수 없습니다.") from None
    except (OSError, ValueError, KeyError):
        raise HTTPException(503, "백업 디렉터리의 접근 권한과 예약 설정을 확인해 주세요.") from None


@router.get("", response_model=Overview)
@limiter.limit("60/minute")
async def overview(request: Request, manager: Manager):
    with backup_errors():
        return await asyncio.to_thread(manager.overview)


@router.put("/settings", response_model=Overview)
@limiter.limit("20/minute")
async def configure(request: Request, manager: Manager, settings: Schedule):
    with backup_errors():
        await asyncio.to_thread(manager.configure, settings)
        return await asyncio.to_thread(manager.overview)


@router.post("", status_code=202)
@limiter.limit("10/minute")
async def start_backup(request: Request, manager: Manager):
    with backup_errors():
        await manager.start("manual")
    return {"accepted": True}


@router.post("/{filename}/verify")
@limiter.limit("10/minute")
async def verify(request: Request, filename: str, manager: Manager):
    with backup_errors():
        try:
            await asyncio.to_thread(archive.verify_snapshot, manager.directory, filename)
        except ValueError:
            raise HTTPException(422, "스냅샷 구성 또는 체크섬이 일치하지 않습니다.") from None
    return {"valid": True}


@router.get("/{filename}/download")
@limiter.limit("10/minute")
async def download(request: Request, filename: str, manager: Manager):
    with backup_errors():
        source = await asyncio.to_thread(archive.open_snapshot, manager.directory, filename)
        try:
            info = await asyncio.to_thread(archive.inspect_snapshot, source, filename)
        except ValueError:
            source.close()
            raise HTTPException(422, "올바른 백업 스냅샷이 아닙니다.") from None
        except BaseException:
            source.close()
            raise

    async def chunks():
        try:
            while block := await asyncio.to_thread(source.read, 1024 * 1024):
                yield block
        finally:
            source.close()

    return StreamingResponse(chunks(), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"',
                                      "Content-Length": str(info.size_bytes), "X-Accel-Buffering": "no"},
                             background=BackgroundTask(source.close))


@router.delete("/{filename}", status_code=204)
@limiter.limit("30/minute")
async def remove(request: Request, filename: str, manager: Manager):
    with backup_errors():
        await asyncio.to_thread(manager.remove, filename)
