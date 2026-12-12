import asyncio
import hashlib
import json
import sqlite3
import stat
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from zipfile import ZipFile

import pytest
from sqlalchemy.engine import URL

from services import backup_archive as backup

CAT = "a" * 32 + ".svg"
PNG = "b" * 32 + ".png"
GIF = "c" * 32 + ".gif"


def create(api, root: Path, trigger="manual"):
    return asyncio.run(backup.create_snapshot(root / "backups", api.sessions.kw["bind"], root,
                                              trigger, root / "icon-files"))


def register_icon(root, key, data, mime="image/svg+xml"):
    with closing(sqlite3.connect(root / "test.db")) as db:
        db.execute("INSERT INTO icons (name,mime_type,storage_key,sha256) VALUES (?,?,?,?)",
                   (key[:10], mime, key, hashlib.sha256(data).hexdigest()))
        db.commit()


def test_snapshot_is_portable_and_restores_database_and_uploads(api, tmp_path, monkeypatch):
    monkeypatch.setenv("SITE_NAME", "기술 블로그")
    icons = tmp_path / "icon-files"
    icons.mkdir(exist_ok=True)
    (icons / CAT).write_bytes(b"<svg/>")
    register_icon(tmp_path, CAT, (icons / CAT).read_bytes())
    (icons / PNG).write_bytes((tmp_path / "images/1.png").read_bytes())
    register_icon(tmp_path, PNG, (icons / PNG).read_bytes(), "image/png")
    (icons / GIF).write_bytes(b"uncommitted")  # Staged after the snapshot's logical DB time.
    (tmp_path / ".env").write_text("EXCLUDE_SECRET=private")
    (tmp_path / "images/.DS_Store").write_bytes(b"metadata")
    (tmp_path / "images/Thumbs.db").write_bytes(b"thumbs")
    snapshot = create(api, tmp_path, "scheduled")
    directory = tmp_path / "backups"
    assert list(directory.iterdir()) == [directory / snapshot.filename]
    assert snapshot.valid and snapshot.database == "sqlite" and snapshot.trigger == "scheduled"
    assert snapshot.post_count == 3 and snapshot.image_count == 5 and snapshot.icon_count == 2
    assert snapshot.upload_count == 7  # Includes a soft-deleted file and one orphan.
    assert snapshot.site_name == "기술 블로그"
    assert snapshot.size_bytes == (directory / snapshot.filename).stat().st_size
    assert snapshot.created_at.tzinfo == UTC

    moved = directory.rename(tmp_path / "other-mount")
    monkeypatch.setenv("SITE_NAME", "changed")
    assert backup.list_snapshots(moved) == [snapshot]
    backup.verify_snapshot(moved, snapshot.filename)
    with backup.open_snapshot(moved, snapshot.filename) as stream:
        assert backup.inspect_snapshot(stream, snapshot.filename) == snapshot
        assert stream.tell() == 0
        assert stream.read(2) == b"PK"
    with ZipFile(moved / snapshot.filename) as archive:
        meta = json.loads(archive.read("manifest.json"))
        assert meta["version"] == 1 and meta["format"] == "web-blog"
        assert set(archive.namelist()) == {
            "database.sqlite3", "manifest.json", f"icon-files/{CAT}", f"icon-files/{PNG}",
            *(f"uploads/images/{i}.png" for i in range(1, 8))
        }
        for entry in meta["files"]:
            data = archive.read(entry["path"])
            assert len(data) == entry["size_bytes"]
            assert hashlib.sha256(data).hexdigest() == entry["sha256"]
        assert archive.read("uploads/images/1.png") == (tmp_path / "images/1.png").read_bytes()
        restored = tmp_path / "restored.db"
        restored.write_bytes(archive.read("database.sqlite3"))
    with closing(sqlite3.connect(restored)) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert db.execute("SELECT count(*) FROM posts").fetchone() == (4,)
        assert db.execute("SELECT count(*) FROM posts WHERE is_secret").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM posts WHERE status='draft'").fetchone() == (1,)
        with ZipFile(moved / snapshot.filename) as archive:
            for key, digest in db.execute("SELECT storage_key,sha256 FROM icons"):
                data = archive.read(f"icon-files/{key}")
                assert data == (icons / key).read_bytes()
                assert hashlib.sha256(data).hexdigest() == digest
    backup.delete_snapshot(moved, snapshot.filename)
    assert not backup.list_snapshots(moved)


def test_missing_or_modified_icon_blocks_publication(api, tmp_path):
    icons = tmp_path / "icon-files"
    icons.mkdir(exist_ok=True)
    register_icon(tmp_path, CAT, b"<svg/>")
    with pytest.raises(FileNotFoundError):
        create(api, tmp_path)
    (icons / CAT).write_bytes(b"edited")
    with pytest.raises(ValueError, match="Icon differs"):
        create(api, tmp_path)
    assert not list((tmp_path / "backups").iterdir())


def test_unsafe_icon_key_in_database_blocks_publication(api, tmp_path):
    register_icon(tmp_path, "../test.db", b"")
    with pytest.raises(ValueError, match="Invalid icon storage key"):
        create(api, tmp_path)
    assert backup.list_snapshots(tmp_path / "backups") == []


def test_manifest_icon_count_must_match_archived_files(api, tmp_path):
    snapshot = create(api, tmp_path)
    directory = tmp_path / "backups"
    path = directory / snapshot.filename
    with ZipFile(path) as archive:
        data = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(data["manifest.json"])
    manifest["icon_count"] = 1
    data["manifest.json"] = json.dumps(manifest).encode()
    with ZipFile(path, "w") as archive:
        for name, body in data.items():
            archive.writestr(name, body)
    assert not backup.list_snapshots(directory)[0].valid
    with pytest.raises(ValueError, match="Invalid snapshot"):
        backup.verify_snapshot(directory, snapshot.filename)


def test_lost_active_upload_cannot_publish_incomplete_snapshot(api, tmp_path):
    (tmp_path / "images/6.png").unlink()  # Already soft-deleted, not required.
    existing = create(api, tmp_path)
    (tmp_path / "images/2.png").unlink()
    with pytest.raises(RuntimeError, match="active uploads"):
        create(api, tmp_path)
    directory = tmp_path / "backups"
    assert list(directory.iterdir()) == [directory / existing.filename]
    assert backup.list_snapshots(directory) == [existing]


@pytest.mark.parametrize("length", [0, 8])
def test_truncated_active_upload_blocks_publication(api, tmp_path, length):
    existing = create(api, tmp_path, "scheduled")
    image = tmp_path / "images/2.png"
    image.write_bytes(image.read_bytes()[:length])
    with pytest.raises(ValueError, match="Upload size"):
        create(api, tmp_path, "scheduled")
    directory = tmp_path / "backups"
    assert list(directory.iterdir()) == [directory / existing.filename]
    backup.verify_snapshot(directory, existing.filename)


def test_failing_stream_does_not_publish_partial_backup(api, tmp_path, monkeypatch):
    def interrupt(*args):
        assert backup.list_snapshots(tmp_path / "backups") == []
        raise OSError("storage full")

    monkeypatch.setattr(backup, "_write_file", interrupt)
    with pytest.raises(OSError, match="storage full"):
        create(api, tmp_path)
    assert not list((tmp_path / "backups").iterdir())


def test_unrelated_files_and_unsafe_paths_cannot_be_read_or_deleted(tmp_path):
    name = "web-blog-20260101T000000Z-123456abcdef.zip"
    directory = tmp_path / "backups"
    directory.mkdir()
    (tmp_path / name).write_bytes(b"outside")
    for filename in ["notes.txt", "manual.zip", name + ".partial"]:
        (directory / filename).write_bytes(b"unrelated")
    for filename in [f"../{name}", f"..\\{name}", str(tmp_path / name), "manual.zip", name + ".partial"]:
        for fn in (backup.open_snapshot, backup.delete_snapshot, backup.verify_snapshot):
            with pytest.raises(FileNotFoundError):
                fn(directory, filename)
    assert backup.list_snapshots(directory) == []
    assert (tmp_path / name).read_bytes() == b"outside"
    assert len(list(directory.iterdir())) == 3


@pytest.mark.parametrize(("mode", "links"), [(stat.S_IFREG, 2), (stat.S_IFLNK, 1), (stat.S_IFIFO, 1)])
def test_linked_files_and_special_files_are_not_valid_archive_targets(tmp_path, monkeypatch, mode, links):
    name = "web-blog-20260101T000000Z-123456abcdef.zip"
    (tmp_path / name).write_bytes(b"stay out")
    # Simulate POSIX file types on Windows runners where links/FIFOs cannot be created.
    lstat = Path.lstat
    monkeypatch.setattr(Path, "lstat", lambda path: SimpleNamespace(st_mode=mode, st_nlink=links)
                        if path.name == name else lstat(path))
    assert backup.list_snapshots(tmp_path) == []
    for fn in (backup.open_snapshot, backup.delete_snapshot):
        with pytest.raises(FileNotFoundError):
            fn(tmp_path, name)


def test_symlink_uploads_are_rejected(tmp_path, api, monkeypatch):
    lstat = Path.lstat
    monkeypatch.setattr(Path, "lstat", lambda path: SimpleNamespace(st_mode=stat.S_IFLNK)
                        if path.name == "1.png" else lstat(path))
    with pytest.raises(OSError):
        create(api, tmp_path)
    assert backup.list_snapshots(tmp_path / "backups") == []


def test_manifest_listing_does_not_rehash_but_verification_detects_same_size_change(api, tmp_path):
    directory = tmp_path / "backups"
    snapshot = create(api, tmp_path)
    path = directory / snapshot.filename
    with ZipFile(path) as archive:
        data = {name: archive.read(name) for name in archive.namelist()}
    data["uploads/images/1.png"] = b"X" * len(data["uploads/images/1.png"])
    with ZipFile(path, "w") as archive:
        for name, body in data.items():
            archive.writestr(name, body)
    assert backup.list_snapshots(directory)[0].valid
    with pytest.raises(ValueError, match="Invalid snapshot"):
        backup.verify_snapshot(directory, snapshot.filename)


def test_corrupt_and_unsafe_archives_are_visible_for_deletion(api, tmp_path):
    directory = tmp_path / "backups"
    good = create(api, tmp_path)
    bad = create(api, tmp_path)
    unsafe = create(api, tmp_path)
    (directory / bad.filename).write_bytes(b"truncated")
    with ZipFile(directory / unsafe.filename, "a") as archive:
        archive.writestr("../outside", b"x")
    listing = backup.list_snapshots(directory)
    assert len(listing) == 3
    assert [s for s in listing if s.valid] == [good]
    for name in (bad.filename, unsafe.filename):
        with pytest.raises(ValueError):
            backup.verify_snapshot(directory, name)
        backup.delete_snapshot(directory, name)
    assert backup.list_snapshots(directory) == [good]
    assert not (tmp_path / "outside").exists()


def test_pg_dump_uses_exported_snapshot_and_does_not_expose_credentials(monkeypatch, tmp_path):
    url = URL.create("postgresql+asyncpg", username="testuser", password="secret&+pw",
                     host="internal", database="blog", port=5433)
    engine = MagicMock(url=url, dialect=SimpleNamespace(name="postgresql"))
    connection = engine.connect.return_value.__aenter__.return_value
    connection.begin = MagicMock()
    connection.execution_options = AsyncMock()
    connection.scalar = AsyncMock(side_effect=["consistent-id", 5])
    gif = b"GIF89a-test"
    connection.execute = AsyncMock(side_effect=[
        [("images/test.png", len(b"fake image"))],
        [(GIF, hashlib.sha256(gif).hexdigest())],
    ])
    monkeypatch.setenv("ADMIN_PASSWORD", "never-passed")

    async def fake_process(*args, env, stdout, stderr):
        assert connection.begin.return_value.__aexit__.await_count == 0
        assert args[0] == "pg_dump" and "--snapshot=consistent-id" in args and "--format=custom" in args
        assert url.password not in str(args)
        assert env["PGPASSWORD"] == url.password and env["PGPORT"] == "5433"
        assert env["PGDATABASE"] == "blog" and env["PGHOST"] == "internal"
        assert "ADMIN_PASSWORD" not in env
        stdout.write(b"PGDMP-test")
        return SimpleNamespace(wait=AsyncMock(return_value=0), returncode=0)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_process)
    (tmp_path / "images").mkdir()
    (tmp_path / "images/test.png").write_bytes(b"fake image")
    icons = tmp_path / "icon-files"
    icons.mkdir()
    (icons / GIF).write_bytes(gif)
    directory = tmp_path / "backups"
    result = asyncio.run(backup.create_snapshot(directory, engine, tmp_path, "manual", icons))
    connection.execution_options.assert_awaited_once_with(isolation_level="REPEATABLE READ")
    assert "pg_export_snapshot()" in str(connection.scalar.await_args_list[0].args[0])
    assert "storage_key, file_size FROM images" in str(connection.execute.await_args_list[0].args[0])
    assert "storage_key, sha256 FROM icons" in str(connection.execute.await_args_list[1].args[0])
    assert connection.begin.return_value.__aexit__.await_count == 1
    assert result.created_at <= datetime.now(UTC)
    assert result.database == "postgresql" and result.post_count == 5
    assert result.icon_count == 1 and result.upload_count == 1
    with ZipFile(directory / result.filename) as archive:
        assert archive.read("database.dump") == b"PGDMP-test"
        assert archive.read(f"icon-files/{GIF}") == gif
        assert url.password.encode() not in archive.read("manifest.json")


@pytest.mark.parametrize("exit_code", [0, 1])
def test_pg_dump_errors_or_empty_output_are_not_silently_accepted(tmp_path, monkeypatch, exit_code):
    process = SimpleNamespace(wait=AsyncMock(return_value=exit_code), returncode=exit_code)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", AsyncMock(return_value=process))
    with pytest.raises(RuntimeError, match="PostgreSQL dump"):
        asyncio.run(backup._pg_dump(URL.create("postgresql"), "snapshot", tmp_path / "dump"))
