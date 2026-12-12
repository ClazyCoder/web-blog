"""Private immutable files for registered icons. Keys never contain user filenames."""

import hashlib
import logging
import os
import re
import secrets
import stat
from pathlib import Path

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession

from services.icon_files import MAX_ICON_BYTES

_EXTENSIONS = {"image/png": ".png", "image/gif": ".gif", "image/svg+xml": ".svg"}
_KEY = re.compile(r"[0-9a-f]{32}\.(?:png|gif|svg)")
logger = logging.getLogger(__name__)


def icon_directory() -> Path:
    root = Path(os.getenv("ICON_DIR") or "icon-files")
    if root.is_symlink() or root.is_junction():
        raise ValueError("Invalid icon directory")
    return root


def _path(key: str) -> Path:
    if not _KEY.fullmatch(key):
        raise ValueError("Invalid icon key")
    return icon_directory() / key


def write_icon(data: bytes, mime: str) -> str:
    if mime not in _EXTENSIONS or not 0 < len(data) <= MAX_ICON_BYTES:
        raise ValueError("Invalid icon")
    key = secrets.token_hex(16) + _EXTENSIONS[mime]
    path = _path(key)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("xb") as output:
        try:
            if os.name == "posix":
                os.fchmod(output.fileno(), 0o600)
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        except BaseException:
            output.close()
            path.unlink(missing_ok=True)
            raise
    return key


def read_icon(key: str, sha256: str) -> bytes:
    path = _path(key)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("Invalid icon file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as source:
        if not os.path.samestat(info, os.fstat(source.fileno())):
            raise ValueError("Icon file changed")
        data = source.read(MAX_ICON_BYTES + 1)
    if len(data) > MAX_ICON_BYTES or hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError("Icon integrity check failed")
    return data


def remove_icon(key: str) -> None:
    _path(key).unlink(missing_ok=True)


def track_icon_file(db: AsyncSession, key: str, *, created: bool) -> None:
    """Discard an uncommitted upload, or remove a deleted file only after commit."""
    session = db.sync_session
    transaction = session.get_transaction()
    committed = False

    @event.listens_for(session, "after_commit")
    def after_commit(current):
        nonlocal committed
        if not current.in_nested_transaction():
            committed = True

    @event.listens_for(session, "after_transaction_end")
    def finish(current, ended):
        if ended is transaction and committed != created:
            try:
                remove_icon(key)
            except (ValueError, OSError):
                logger.error("icon_file_cleanup_failed")
