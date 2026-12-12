"""
이미지 업로드 라우터 (개선 버전)
"""

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from pathlib import Path
import uuid
from datetime import datetime
import re
from io import BytesIO
import logging
import warnings
from PIL import Image as PILImage, ImageOps
import os
from auth import get_current_user, get_current_user_optional
from db.session import get_db
from models.image import Image
from models.post import Post
from services.image_cleanup import run_cleanup, ORPHAN_TTL_HOURS, SOFT_DELETE_TTL_DAYS
from services.post_visuals import replace_thumbnail_reference
from rate_limit import limiter

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/upload",
    tags=["image"]
)
files_router = APIRouter(tags=["image"])

# 업로드 디렉토리 설정
UPLOAD_DIR = Path("uploads/images")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# 허용된 이미지 확장자
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}

# 최대 파일 크기 (5MB)
MAX_FILE_SIZE = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
IMAGE_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG",
                 ".gif": "GIF", ".webp": "WEBP"}


async def visible_image(filename: str, current_user: dict | None, db: AsyncSession) -> Image:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", filename):
        raise HTTPException(404, "Image not found")
    stmt = select(Image).where(
        Image.storage_key == f"images/{filename}", Image.deleted_at.is_(None),
    )
    if not current_user:
        stmt = stmt.join(Post).where(*Post.public_conditions(), Image.is_temporary.is_(False))
    image = (await db.execute(stmt)).scalar_one_or_none()
    if image is None:
        raise HTTPException(404, "Image not found")
    return image


@files_router.api_route("/uploads/images/{filename}", methods=["GET", "HEAD"])
@limiter.limit("60/minute")
async def get_image_file(
    request: Request,
    filename: str,
    current_user: dict | None = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
):
    image = await visible_image(filename, current_user, db)
    file_path = (UPLOAD_DIR / image.filename).resolve()
    if not file_path.is_relative_to(UPLOAD_DIR.resolve()) or not file_path.is_file():
        raise HTTPException(404, "Image not found")
    # Never trust a client-supplied content type stored by older upload versions.
    media_type = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                  ".gif": "image/gif", ".webp": "image/webp"}.get(file_path.suffix.lower())
    if not media_type:
        raise HTTPException(404, "Image not found")
    return FileResponse(file_path, media_type=media_type,
                        headers={"Cache-Control": "private, no-store"})

# 이미지 최적화 설정
MAX_IMAGE_DIMENSION = 1920  # 최대 너비/높이 (픽셀)
JPEG_QUALITY = 85           # JPEG 압축 품질
WEBP_QUALITY = 80           # WebP 압축 품질


def validate_image(file: UploadFile) -> bool:
    """이미지 파일 유효성 검사"""
    if not file.filename:
        return False

    # 경로 탐색 방지: resolve() 후 UPLOAD_DIR 하위인지 검증
    safe_name = sanitize_filename(file.filename)
    resolved = (UPLOAD_DIR / safe_name).resolve()
    if not resolved.is_relative_to(UPLOAD_DIR.resolve()):
        return False

    # 파일 확장자 체크
    file_ext = Path(file.filename).suffix.lower()
    if file_ext not in ALLOWED_EXTENSIONS:
        return False

    # Content-Type 체크
    if not file.content_type or not file.content_type.startswith("image/"):
        return False

    return True


def sanitize_filename(filename: str) -> str:
    """
    XSS 방지: 파일명 sanitize
    - 위험한 문자 제거
    - 경로 탐색 공격 방지 (../, ..\\ 등)
    """
    # 파일명과 확장자 분리
    name = Path(filename).stem
    ext = Path(filename).suffix.lower()

    # 위험한 문자 제거 (영문자, 숫자, 언더스코어, 하이픈만 허용)
    safe_name = re.sub(r'[^a-zA-Z0-9_-]', '_', name)

    # 빈 문자열 방지
    if not safe_name:
        safe_name = "file"

    # 최대 길이 제한 (50자)
    safe_name = safe_name[:50]

    return f"{safe_name}{ext}"


def generate_unique_filename(original_filename: str) -> str:
    """고유한 파일명 생성"""
    # 원본 파일명 sanitize
    safe_filename = sanitize_filename(original_filename)
    file_ext = Path(safe_filename).suffix.lower()

    # 타임스탬프와 UUID로 고유한 파일명 생성
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    unique_id = str(uuid.uuid4())[:8]
    return f"{timestamp}_{unique_id}{file_ext}"


def optimize_image(file_path: Path) -> tuple[int, int | None, int | None]:
    """
    이미지 리사이징 및 최적화

    - EXIF orientation 자동 보정
    - 최대 크기(1920px) 초과 시 비율 유지하며 리사이징
    - 포맷별 품질 최적화 (JPEG/WebP 압축, PNG 최적화)
    - GIF 애니메이션은 리사이징 없이 원본 유지

    Args:
        file_path: 저장된 이미지 파일 경로

    Returns:
        (optimized_file_size, width, height)
    """
    try:
        with PILImage.open(file_path) as img:
            original_format = (img.format or "JPEG").upper()

            # GIF 애니메이션은 최적화 건너뜀 (프레임 보존)
            if original_format == "GIF" and getattr(img, "n_frames", 1) > 1:
                width, height = img.size
                return file_path.stat().st_size, width, height

            # EXIF orientation 자동 보정 (회전된 사진 처리)
            img = ImageOps.exif_transpose(img)

            # 리사이징 (최대 크기 초과 시 비율 유지)
            width, height = img.size
            if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
                img.thumbnail(
                    (MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION),
                    PILImage.LANCZOS,
                )
                width, height = img.size
                logger.info(
                    f"Image resized: {file_path.name} -> {width}x{height}"
                )

            # 포맷별 최적화 옵션
            save_kwargs: dict = {}
            if original_format in ("JPEG", "JPG"):
                # RGBA/P 모드 -> RGB 변환 (JPEG는 투명도 미지원)
                if img.mode in ("RGBA", "P"):
                    img = img.convert("RGB")
                save_kwargs = {"quality": JPEG_QUALITY, "optimize": True}
            elif original_format == "PNG":
                save_kwargs = {"optimize": True}
            elif original_format == "WEBP":
                save_kwargs = {"quality": WEBP_QUALITY, "method": 6}
            elif original_format == "GIF":
                # 단일 프레임 GIF
                save_kwargs = {"optimize": True}

            # 최적화된 이미지 저장 (원본 덮어쓰기)
            img.save(file_path, format=original_format, **save_kwargs)

        optimized_size = file_path.stat().st_size
        logger.info(
            f"Image optimized: {file_path.name} ({optimized_size} bytes, {width}x{height})"
        )
        return optimized_size, width, height

    except Exception as e:
        logger.warning(f"Image optimization failed for {file_path.name}: {e}")
        # 최적화 실패 = 파일이 손상됨 → 삭제하고 예외 전파
        try:
            file_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


@router.post("/image")
@limiter.limit("30/minute")
async def upload_image(
    request: Request,
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    이미지 업로드 엔드포인트 (인증 필요, 개선 버전)

    Args:
        file: 업로드할 이미지 파일
        current_user: 현재 로그인한 사용자 (JWT 검증)
        db: 비동기 데이터베이스 세션

    Returns:
        {
            "success": true,
            "id": 1,
            "url": "http://localhost:8000/uploads/images/20240208_123456_abc123.jpg",
            "storage_key": "images/20240208_123456_abc123.jpg",
            "filename": "20240208_123456_abc123.jpg",
            "original_filename": "my-image.jpg",
            "size": 123456,
            "width": 1920,
            "height": 1080
        }
    """

    # 파일 유효성 검사
    if not validate_image(file):
        raise HTTPException(
            status_code=400,
            detail="Invalid image file. Allowed formats: jpg, jpeg, png, gif, webp"
        )

    file_path = None
    try:
        # 파일 크기 체크 (스트리밍 방식, 메모리 보호)
        chunks = []
        total = 0
        chunk_size = 64 * 1024  # 64 KB
        while True:
            chunk = await file.read(chunk_size)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_FILE_SIZE:
                raise HTTPException(
                    status_code=400,
                    detail=f"File size exceeds maximum allowed size of {MAX_FILE_SIZE // (1024 * 1024)}MB"
                )
            chunks.append(chunk)
        content = b"".join(chunks)
        # 실제 이미지 포맷 검증 (magic bytes)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", PILImage.DecompressionBombWarning)
                with PILImage.open(BytesIO(content)) as probe:
                    if (probe.format != IMAGE_FORMATS[Path(file.filename).suffix.lower()]
                            or probe.width * probe.height > MAX_IMAGE_PIXELS):
                        raise ValueError("Unsupported image format or dimensions")
                    detected_mime = PILImage.MIME[probe.format]
                    probe.verify()
        except Exception:
            raise HTTPException(
                status_code=400,
                detail="File is not a valid image"
            )
        file_size = len(content)

        # 고유한 파일명 생성 (storage_key)
        unique_filename = generate_unique_filename(
            file.filename or "image.jpg")
        storage_key = f"images/{unique_filename}"  # 스토리지 키
        file_path = UPLOAD_DIR / unique_filename

        # 파일 저장 (원본)
        with open(file_path, "wb") as buffer:
            buffer.write(content)

        # 이미지 리사이징 및 최적화
        file_size, width, height = optimize_image(file_path)

        # DB에 이미지 정보 저장 (최적화된 크기 반영)
        new_image = Image(
            storage_key=storage_key,  # 실제 저장 경로
            original_filename=file.filename or "image.jpg",
            file_size=file_size,
            mime_type=detected_mime,
            width=width,
            height=height,
            is_temporary=True,  # 게시글에 연결되지 않은 임시 이미지
        )

        db.add(new_image)
        await db.commit()
        await db.refresh(new_image)

        # URL 동적 생성
        base_url = os.getenv("BASE_URL", "http://localhost:8000")

        return {
            "success": True,
            "id": new_image.id,
            "url": new_image.get_url(base_url),  # 동적 생성
            "storage_key": new_image.storage_key,
            "filename": new_image.filename,  # property로 추출
            "original_filename": file.filename,
            "size": file_size,
            "width": width,
            "height": height
        }

    except HTTPException:
        raise
    except Exception:
        await db.rollback()
        logger.exception("Failed to upload image")
        # 에러 발생 시 파일 삭제
        if file_path and file_path.exists():
            file_path.unlink()
        raise HTTPException(
            status_code=500,
            detail="Internal server error"
        )
    finally:
        await file.close()


@router.get("/temp/{filename}")
@limiter.limit("60/minute")
async def get_temp_image_info(
    request: Request,
    filename: str,
    current_user: dict | None = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db)
):
    """
    임시 이미지 정보 조회 (파일명으로)
    """
    image = await visible_image(filename, current_user, db)

    base_url = os.getenv("BASE_URL", "http://localhost:8000")
    return image.to_dict(base_url)


@router.delete("/image/{filename}")
@limiter.limit("60/minute")
async def delete_image(
    request: Request,
    filename: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    이미지 삭제 엔드포인트 (인증 필요)

    Args:
        filename: 삭제할 이미지 파일명
        current_user: 현재 로그인한 사용자 (JWT 검증)
        db: 비동기 데이터베이스 세션
    """
    # Keep the same post-before-image lock order as editing and MCP approval.
    key = f"images/{filename}"
    owner = await db.scalar(select(Image.post_id).where(Image.storage_key == key))
    post = None
    if owner:
        post = await db.scalar(select(Post).where(Post.id == owner).with_for_update())
    image = await db.scalar(select(Image).where(Image.storage_key == key).with_for_update())
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")
    if image.post_id != owner:
        raise HTTPException(409, "Image ownership changed")

    try:
        if post:
            post.thumbnail_source = replace_thumbnail_reference(post.thumbnail_source, key)
        # 실제 파일 삭제
        # storage_key에서 실제 파일 경로 추출
        file_path = UPLOAD_DIR / image.filename
        file_path.unlink(missing_ok=True)

        # DB에서 소프트 삭제 (개선: deleted_at 사용)
        image.deleted_at = datetime.now()
        await db.commit()

        return {
            "success": True,
            "message": f"Image {filename} deleted successfully"
        }
    except Exception:
        await db.rollback()
        logger.exception("Failed to delete image")
        raise HTTPException(
            status_code=500,
            detail="Internal server error"
        )


# ==================== 관리 엔드포인트 ====================

@router.get("/admin/orphans")
@limiter.exempt
async def get_orphan_stats(
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    고아 이미지 현황 조회 (인증 필요)
    
    Returns:
        고아 이미지 통계 및 정리 정책 정보
    """
    from datetime import timedelta

    now = datetime.now()
    cutoff = now - timedelta(hours=ORPHAN_TTL_HOURS)

    # 전체 이미지 수
    total_stmt = select(func.count(Image.id)).where(Image.deleted_at.is_(None))
    total = (await db.execute(total_stmt)).scalar() or 0

    # 임시(orphan) 이미지 수 (연결 안 됨 + 아직 삭제 안 됨)
    orphan_stmt = select(func.count(Image.id)).where(
        and_(
            Image.is_temporary.is_(True),
            Image.post_id.is_(None),
            Image.deleted_at.is_(None),
        )
    )
    orphan_count = (await db.execute(orphan_stmt)).scalar() or 0

    # 정리 대상 (TTL 초과)
    expired_stmt = select(func.count(Image.id)).where(
        and_(
            Image.is_temporary.is_(True),
            Image.post_id.is_(None),
            Image.deleted_at.is_(None),
            Image.created_at < cutoff,
            Image.mcp_managed.is_(False),
        )
    )
    expired_count = (await db.execute(expired_stmt)).scalar() or 0

    # soft-deleted 이미지 수
    soft_deleted_stmt = select(func.count(Image.id)).where(
        Image.deleted_at.isnot(None)
    )
    soft_deleted_count = (await db.execute(soft_deleted_stmt)).scalar() or 0

    # 영구 삭제 대상
    purge_cutoff = now - timedelta(days=SOFT_DELETE_TTL_DAYS)
    purgeable_stmt = select(func.count(Image.id)).where(
        and_(
            Image.deleted_at.isnot(None),
            Image.deleted_at < purge_cutoff,
            Image.mcp_managed.is_(False),
        )
    )
    purgeable_count = (await db.execute(purgeable_stmt)).scalar() or 0

    return {
        "total_active_images": total,
        "orphan_images": orphan_count,
        "orphan_expired": expired_count,
        "soft_deleted_images": soft_deleted_count,
        "purgeable_images": purgeable_count,
        "policy": {
            "orphan_ttl_hours": ORPHAN_TTL_HOURS,
            "soft_delete_ttl_days": SOFT_DELETE_TTL_DAYS,
        }
    }


@router.get("/admin/orphans/list")
@limiter.exempt
async def get_orphan_list(
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    고아 이미지 목록 조회 (인증 필요)
    
    Returns:
        고아 이미지 리스트 (is_temporary=True, post_id=None, deleted_at=None)
    """
    import os

    stmt = select(Image).where(
        and_(
            Image.is_temporary.is_(True),
            Image.post_id.is_(None),
            Image.deleted_at.is_(None),
        )
    ).order_by(Image.created_at.desc())

    result = await db.execute(stmt)
    orphans = result.scalars().all()

    base_url = os.getenv("BASE_URL", "http://localhost:8000")
    return {
        "total": len(orphans),
        "images": [img.to_dict(base_url) for img in orphans],
    }


@router.post("/admin/cleanup")
@limiter.limit("60/minute")
async def trigger_cleanup(
    request: Request,
    current_user: dict = Depends(get_current_user),
):
    """
    고아 이미지 강제 정리 수동 실행 (인증 필요)
    
    Returns:
        정리 결과 요약
    """
    result = await run_cleanup(use_lock=False, force_orphan_cleanup=True)
    return result
