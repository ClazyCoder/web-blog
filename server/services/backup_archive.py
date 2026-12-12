"""Self-contained blog snapshots. Only complete ZIP files are visible to readers."""

import asyncio
import hashlib
import os
import re
import secrets
import stat
import struct
import tempfile
import zlib
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath
from typing import BinaryIO, Literal, NamedTuple
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile

import aiosqlite
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, NonNegativeInt
from sqlalchemy import text
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncEngine

Trigger = Literal["manual", "scheduled"]
Database = Literal["postgresql", "sqlite"]
_NAME = re.compile(r"web-blog-[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}\.zip")
_DUMP = {"postgresql": "database.dump", "sqlite": "database.sqlite3"}
_MANIFEST_LIMIT = 16 * 1024 * 1024
_POST_COUNT = "SELECT count(*) FROM posts WHERE deleted_at IS NULL"
_IMAGE_FILES = "SELECT storage_key, file_size FROM images WHERE deleted_at IS NULL"
_ICON_FILES = "SELECT storage_key, sha256 FROM icons"
_ICON_NAME = re.compile(r"icon-files/[0-9a-f]{32}\.(?:svg|gif|png)")


class _Inventory(NamedTuple):
    posts: int
    images: dict[str, int]
    icons: list[tuple[str, str]]


class Snapshot(BaseModel):
    filename: str
    created_at: AwareDatetime
    size_bytes: int
    valid: bool
    trigger: Trigger | None = None
    database: Database | None = None
    post_count: int | None = None
    image_count: int | None = None
    icon_count: int | None = None
    upload_count: int | None = None
    site_name: str | None = None


class _Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    path: str
    size_bytes: NonNegativeInt
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class _Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    format: Literal["web-blog"]
    version: Literal[1]
    created_at: AwareDatetime
    trigger: Trigger
    database: Database
    site_name: str
    post_count: NonNegativeInt
    image_count: NonNegativeInt
    icon_count: NonNegativeInt
    files: list[_Entry]

    def summary(self, filename: str, size: int) -> Snapshot:
        return Snapshot(filename=filename, size_bytes=size, valid=True,
                        upload_count=len(self.files) - self.icon_count - 1,
                        **self.model_dump(exclude={"files", "format", "version"}))


def _regular(path: Path) -> os.stat_result:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise FileNotFoundError("Expected a regular file")
    return info


def _open_regular(path: Path) -> BinaryIO:
    info = _regular(path)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    source = os.fdopen(os.open(path, flags), "rb")
    if not os.path.samestat(info, os.fstat(source.fileno())):
        source.close()
        raise FileNotFoundError("File changed before opening")
    return source


def _snapshot_path(directory: Path, filename: str) -> Path:
    if not _NAME.fullmatch(filename) or directory.is_symlink() or directory.is_junction():
        raise FileNotFoundError("Unknown snapshot")
    return directory / filename


def open_snapshot(directory: Path, filename: str) -> BinaryIO:
    """The caller owns this stream and must close it, including on disconnect."""
    return _open_regular(_snapshot_path(directory, filename))


def delete_snapshot(directory: Path, filename: str) -> None:
    path = _snapshot_path(directory, filename)
    _regular(path)
    path.unlink()


def _check_upload(name: str) -> None:
    # Blog upload storage keys have exactly one directory component.
    if (not re.fullmatch(r"uploads/images/[A-Za-z0-9_-][A-Za-z0-9_.-]*", name)
            or name.endswith(".") or PureWindowsPath(name).is_reserved()):
        raise ValueError("Invalid upload name")


def _read_archive(source: BinaryIO, *, verify: bool) -> _Manifest:
    """Listing reads the central directory and bounded manifest only."""
    try:
        with ZipFile(source) as archive:
            members = archive.infolist()
            if len(members) != len(archive.NameToInfo):
                raise ValueError("Duplicate ZIP member")
            for member in members:
                if (member.orig_filename != member.filename or member.flag_bits & 1
                        or member.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
                        or stat.S_IFMT(member.external_attr >> 16) not in (0, stat.S_IFREG)):
                    raise ValueError("Unsupported ZIP member")
            meta = archive.getinfo("manifest.json")
            if meta.file_size > _MANIFEST_LIMIT:
                raise ValueError("Manifest is too large")
            manifest = _Manifest.model_validate_json(archive.read(meta))
            dump = _DUMP[manifest.database]
            expected = {entry.path for entry in manifest.files}
            if (len(expected) != len(manifest.files) or dump not in expected
                    or "manifest.json" in expected or expected | {"manifest.json"} != set(archive.namelist())
                    or archive.getinfo(dump).file_size == 0
                    or manifest.icon_count != sum(bool(_ICON_NAME.fullmatch(name)) for name in expected)
                    or manifest.image_count > len(expected) - manifest.icon_count - 1):
                raise ValueError("Invalid snapshot contents")
            for entry in manifest.files:
                if _ICON_NAME.fullmatch(entry.path):
                    if not entry.size_bytes:
                        raise ValueError("Empty icon file")
                elif entry.path != dump:
                    _check_upload(entry.path)
                if archive.getinfo(entry.path).file_size != entry.size_bytes:
                    raise ValueError("Snapshot size mismatch")
                if verify:
                    with archive.open(entry.path) as stream:
                        if hashlib.file_digest(stream, "sha256").hexdigest() != entry.sha256:
                            raise ValueError("Snapshot checksum mismatch")
            return manifest
    except (BadZipFile, KeyError, ValueError, EOFError, NotImplementedError, struct.error, zlib.error) as exc:
        raise ValueError("Invalid snapshot") from exc


def inspect_snapshot(source: BinaryIO, filename: str) -> Snapshot:
    """Validate the manifest on the same open file that will be served."""
    try:
        return _read_archive(source, verify=False).summary(filename, os.fstat(source.fileno()).st_size)
    finally:
        source.seek(0)


def verify_snapshot(directory: Path, filename: str) -> None:
    with open_snapshot(directory, filename) as source:
        _read_archive(source, verify=True)


def list_snapshots(directory: Path) -> list[Snapshot]:
    if not directory.exists():
        return []
    if directory.is_symlink() or directory.is_junction():
        raise ValueError("Invalid snapshot directory")
    items = []
    for path in directory.iterdir():
        if not _NAME.fullmatch(path.name):
            continue
        try:
            with open_snapshot(directory, path.name) as source:
                try:
                    items.append(inspect_snapshot(source, path.name))
                except ValueError:
                    info = os.fstat(source.fileno())
                    items.append(Snapshot(filename=path.name, size_bytes=info.st_size, valid=False,
                                          created_at=datetime.fromtimestamp(info.st_mtime, UTC)))
        except FileNotFoundError:
            continue  # Removed concurrently, or not a regular file.
    return sorted(items, key=lambda item: (item.created_at, item.filename), reverse=True)


async def _pg_dump(url: URL, snapshot_id: str, target: Path) -> None:
    # Avoid connection strings in the command line or database diagnostics in logs.
    env = {name: os.environ[name] for name in ("PATH", "SystemRoot", "HOME", "LANG", "PGSSLMODE", "PGSSLROOTCERT")
           if name in os.environ}
    env.update(PGHOST=url.host or "", PGPORT=str(url.port or 5432), PGUSER=url.username or "",
               PGDATABASE=url.database or "", PGPASSWORD=url.password or "", PGCONNECT_TIMEOUT="15")
    with target.open("xb") as output:
        process = await asyncio.create_subprocess_exec(
            "pg_dump", "--format=custom", "--no-password", "--lock-wait-timeout=30s",
            f"--snapshot={snapshot_id}", env=env, stdout=output, stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            async with asyncio.timeout(3600):
                if await process.wait():
                    raise RuntimeError("PostgreSQL dump failed")
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
    with target.open("rb") as source:
        if source.read(5) != b"PGDMP":
            raise RuntimeError("PostgreSQL dump is incomplete")


async def _database_copy(engine: AsyncEngine, target: Path) -> _Inventory:
    async with engine.connect() as connection:
        if engine.dialect.name == "sqlite":
            raw = await connection.get_raw_connection()
            async with aiosqlite.connect(target) as copy:
                await raw.driver_connection.backup(copy, pages=512)
                posts = (await copy.execute_fetchall(_POST_COUNT))[0][0]
                images = dict(await copy.execute_fetchall(_IMAGE_FILES))
                icons = [(key, digest) for key, digest in await copy.execute_fetchall(_ICON_FILES)]
        else:
            # pg_dump imports the very same MVCC snapshot used for counts and required files.
            await connection.execution_options(isolation_level="REPEATABLE READ")
            async with connection.begin():
                snapshot_id = await connection.scalar(text("SELECT pg_export_snapshot()"))
                posts = await connection.scalar(text(_POST_COUNT))
                images = {key: size for key, size in await connection.execute(text(_IMAGE_FILES))}
                icons = [(key, digest) for key, digest in await connection.execute(text(_ICON_FILES))]
                await _pg_dump(engine.url, snapshot_id, target)
    return _Inventory(posts, images, icons)


def _write_file(archive: ZipFile, path: Path, name: str) -> _Entry:
    digest = hashlib.sha256()
    with _open_regular(path) as stream, archive.open(name, "w", force_zip64=True) as member:
        before = os.fstat(stream.fileno())
        size = 0
        while chunk := stream.read(1024 * 1024):
            size += member.write(chunk)
            digest.update(chunk)
        after = os.fstat(stream.fileno())
        if size != before.st_size or before.st_mtime_ns != after.st_mtime_ns:
            raise RuntimeError("File changed during backup")
    return _Entry(path=name, size_bytes=size, sha256=digest.hexdigest())


def _pack(path: Path, dump: Path, images: Path, icons: Path, inventory: _Inventory, manifest: _Manifest) -> Snapshot:
    with path.open("xb") as output:
        if os.name == "posix":
            os.fchmod(output.fileno(), 0o600)
        with ZipFile(output, "w") as archive:
            # Uploaded images and custom-format PostgreSQL archives are already compressed.
            if manifest.database == "sqlite":
                archive.compression = ZIP_DEFLATED
            manifest.files.append(_write_file(archive, dump, dump.name))
            archive.compression = ZIP_STORED
            # An upload transaction may have staged an icon before committing its DB row.
            # Only the keys from the exported database snapshot belong to this archive.
            if len(dict(inventory.icons)) != len(inventory.icons):
                raise ValueError("Duplicate icon storage key")
            for key, expected_sha in sorted(inventory.icons):
                name = f"icon-files/{key}"
                if not _ICON_NAME.fullmatch(name):
                    raise ValueError("Invalid icon storage key")
                entry = _write_file(archive, icons / key, name)
                if not entry.size_bytes or entry.sha256 != expected_sha:
                    raise ValueError("Icon differs from database snapshot")
                manifest.files.append(entry)
            required = inventory.images.copy()
            for image in sorted(images.iterdir()):
                if image.name.startswith(".") or image.name.lower() in {"thumbs.db", "desktop.ini"}:
                    continue
                name = f"uploads/images/{image.name}"
                _check_upload(name)
                entry = _write_file(archive, image, name)
                expected_size = required.pop(f"images/{image.name}", None)
                if expected_size is not None and (not entry.size_bytes or entry.size_bytes != expected_size):
                    raise ValueError("Upload size differs from database snapshot")
                manifest.files.append(entry)
            if required:
                raise RuntimeError("One or more active uploads are missing")
            payload = manifest.model_dump_json().encode()
            if len(payload) > _MANIFEST_LIMIT:
                raise ValueError("Manifest is too large")
            archive.writestr("manifest.json", payload, compress_type=ZIP_DEFLATED)
        output.flush()
        os.fsync(output.fileno())
        return manifest.summary(path.name, output.tell())


async def create_snapshot(directory: Path, engine: AsyncEngine, uploads: Path, trigger: Trigger,
                          icons: Path) -> Snapshot:
    images = uploads / "images"
    if (any(p.is_symlink() or p.is_junction() for p in (directory, uploads, images, icons))
            or not images.is_dir() or directory.resolve().is_relative_to(images.resolve())
            or directory.resolve().is_relative_to(icons.resolve())
            or icons.resolve().is_relative_to(images.resolve())):
        raise ValueError("Invalid backup, upload or icon directory")
    database = engine.dialect.name
    if database not in _DUMP:
        raise ValueError("Unsupported database")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    created = datetime.now(UTC)
    filename = f"web-blog-{created:%Y%m%dT%H%M%SZ}-{secrets.token_hex(6)}.zip"
    # Keep all staging files private and on the destination filesystem for atomic publication.
    with tempfile.TemporaryDirectory(dir=directory, prefix=".building-") as tmp:
        dump = Path(tmp) / _DUMP[database]
        staging = Path(tmp) / filename
        inventory = await _database_copy(engine, dump)
        manifest = _Manifest(format="web-blog", version=1, created_at=created, trigger=trigger,
                             database=database, site_name=os.getenv("SITE_NAME", "YSG Blog"),
                             post_count=inventory.posts, icon_count=len(inventory.icons),
                             image_count=len(inventory.images), files=[])
        task = asyncio.create_task(asyncio.to_thread(_pack, staging, dump, images, icons, inventory, manifest))
        try:
            result = await asyncio.shield(task)
        except asyncio.CancelledError:
            # A running worker thread must finish before its temporary directory is removed.
            await task
            raise
        staging.replace(directory / filename)
        return result
