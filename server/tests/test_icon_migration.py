"""Round-trip the actual Alembic revisions in an isolated SQLite database."""
from hashlib import sha256
from importlib import import_module
from io import StringIO
import re

from alembic.migration import MigrationContext
from alembic.operations import Operations
import pytest
from sqlalchemy import create_engine, inspect

from services import icon_storage

initial = import_module("blog.versions.982bf9107dce_post_visuals")
migration = import_module("blog.versions.e4ac0b8d87f1_icon_volume")
icons = [
    (3, "별", "image/svg+xml", b"<svg><circle r='8'/></svg>"),
    (4, "GIF", "image/gif", b"GIF89a\x00\xff"),
    (8, "PNG", "image/png", b"\x89PNG\r\n\x1a\n\x00\x01"),
]


@pytest.fixture
def legacy(tmp_path, monkeypatch):
    volume = tmp_path / "icons"
    monkeypatch.setenv("ICON_DIR", str(volume))
    with create_engine("sqlite://").begin() as db, Operations.context(MigrationContext.configure(db)):
        db.exec_driver_sql("CREATE TABLE posts(id INTEGER PRIMARY KEY)")
        initial.upgrade()
        db.exec_driver_sql("INSERT INTO posts VALUES (1, 'icon:3')")
        db.exec_driver_sql("INSERT INTO icons VALUES (?, ?, ?, ?)", icons)
        db.exec_driver_sql("INSERT INTO icons VALUES (90, 'old', 'image/png', X'01')")
        db.exec_driver_sql("DELETE FROM icons WHERE id = 90")
        yield db, volume


def test_icon_volume_roundtrip(legacy):
    db, volume = legacy
    migration.upgrade()
    schema = inspect(db)
    columns = {c["name"]: c for c in schema.get_columns("icons")}
    assert "data" not in columns
    for name, length in (("storage_key", 36), ("sha256", 64)):
        assert not columns[name]["nullable"] and columns[name]["type"].length == length
    assert schema.get_unique_constraints("icons")[0]["name"] == "uq_icons_storage_key"
    rows = db.exec_driver_sql("SELECT id,name,mime_type,storage_key,sha256 FROM icons ORDER BY id").all()
    for row, old, ext in zip(rows, icons, ["svg", "gif", "png"], strict=True):
        assert row[:3] == old[:3]
        assert re.fullmatch(r"[0-9a-f]{32}\." + ext, row.storage_key)
        assert (volume / row.storage_key).read_bytes() == old[3]
        assert row.sha256 == sha256(old[3]).hexdigest()
    migration.downgrade()
    assert db.exec_driver_sql("SELECT * FROM icons ORDER BY id").all() == icons
    assert db.exec_driver_sql("SELECT thumbnail_source FROM posts").scalar() == "icon:3"
    assert all((volume / row.storage_key).exists() for row in rows)
    assert db.exec_driver_sql("INSERT INTO icons(name, mime_type, data) VALUES ('new', 'image/png', X'01')").lastrowid == 91


def test_empty_icons_keep_deleted_id_high_water(legacy):
    db, _ = legacy
    db.exec_driver_sql("DELETE FROM icons")
    migration.upgrade()
    result = db.exec_driver_sql("INSERT INTO icons(name, mime_type, storage_key, sha256) VALUES ('x','image/png','k','h')")
    assert result.lastrowid == 91


def test_failed_write_restores_schema_and_preserves_existing_file(legacy, monkeypatch):
    db, volume = legacy
    volume.mkdir()
    existing = volume / ("f" * 32 + ".gif")
    existing.write_bytes(b"existing")
    with monkeypatch.context() as patch:
        patch.setattr(icon_storage.secrets, "token_hex", lambda _: "f" * 32)
        with pytest.raises(FileExistsError):
            migration.upgrade()
    assert list(volume.iterdir()) == [existing] and existing.read_bytes() == b"existing"
    assert db.exec_driver_sql("SELECT * FROM icons ORDER BY id").all() == icons
    migration.upgrade()
    assert existing.read_bytes() == b"existing"


def test_downgrade_rejects_corrupted_file_and_can_retry(legacy):
    db, volume = legacy
    migration.upgrade()
    path = volume / db.exec_driver_sql("SELECT storage_key FROM icons WHERE id=8").scalar()
    path.write_bytes(b"changed")
    with pytest.raises(ValueError):
        migration.downgrade()
    assert "data" not in {col["name"] for col in inspect(db).get_columns("icons")}
    path.write_bytes(icons[2][3])
    migration.downgrade()
    assert db.exec_driver_sql("SELECT * FROM icons ORDER BY id").all() == icons


@pytest.mark.parametrize("run", [migration.upgrade, migration.downgrade])
def test_offline_postgresql_requires_empty_table(run):
    sql = StringIO()
    context = MigrationContext.configure(dialect_name="postgresql", opts={"as_sql": True, "output_buffer": sql})
    with Operations.context(context):
        run()
    script = sql.getvalue()
    assert "LOCK TABLE icons IN ACCESS EXCLUSIVE MODE" in script
    assert script.index("IF EXISTS (SELECT 1 FROM icons)") < script.index("RAISE EXCEPTION") < script.index("DROP COLUMN")
