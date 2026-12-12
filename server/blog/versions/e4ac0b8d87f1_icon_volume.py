"""Move reusable icons from BLOBs to the private icon volume.

Revision ID: e4ac0b8d87f1
Revises: 982bf9107dce
"""
from contextlib import ExitStack
from hashlib import sha256

from alembic import op
import sqlalchemy as sa

from services import icon_storage

revision = "e4ac0b8d87f1"
down_revision = "982bf9107dce"
branch_labels = depends_on = None


def _offline(to_files):
    if op.get_context().dialect.name != "postgresql":
        raise RuntimeError("Run the icon volume migration online")
    # Keep the guard and DDL in one statement even outside a transaction script.
    changes = (
        "ADD COLUMN storage_key VARCHAR(36) NOT NULL, ADD COLUMN sha256 VARCHAR(64) NOT NULL, "
        "ADD CONSTRAINT uq_icons_storage_key UNIQUE (storage_key), DROP COLUMN data"
        if to_files else "ADD COLUMN data BYTEA NOT NULL, DROP COLUMN storage_key, DROP COLUMN sha256"
    )
    op.execute(f"""DO $$ BEGIN
        LOCK TABLE icons IN ACCESS EXCLUSIVE MODE;
        IF EXISTS (SELECT 1 FROM icons) THEN
            RAISE EXCEPTION 'Run the icon volume migration online with ICON_DIR mounted';
        END IF;
        ALTER TABLE icons {changes};
    END $$""")


def _convert(to_files):
    if op.get_context().as_sql:
        return _offline(to_files)
    db = op.get_bind()
    seq = None
    if db.dialect.name == "sqlite":
        # Start a real transaction before DDL on sqlite3 in legacy transaction mode.
        db.exec_driver_sql("UPDATE icons SET id = id WHERE 0")
        seq = db.scalar(sa.text("SELECT seq FROM sqlite_sequence WHERE name = 'icons'"))

    with ExitStack() as staged:
        with db.begin_nested():
            if to_files:
                op.add_column("icons", sa.Column("storage_key", sa.String(36)))
                op.add_column("icons", sa.Column("sha256", sa.String(64)))
            else:
                op.add_column("icons", sa.Column("data", sa.LargeBinary()))

            # Fetch only one BLOB at a time. Keep the original column until all copies verify.
            for ident, mime in db.execute(sa.text("SELECT id, mime_type FROM icons ORDER BY id")).all():
                params = {"id": ident}
                if to_files:
                    data = bytes(db.scalar(sa.text("SELECT data FROM icons WHERE id = :id"), params))
                    key = icon_storage.write_icon(data, mime)
                    staged.callback(icon_storage.remove_icon, key)
                    digest = sha256(data).hexdigest()
                    icon_storage.read_icon(key, digest)
                    db.execute(sa.text("UPDATE icons SET storage_key = :key, sha256 = :digest WHERE id = :id"),
                               dict(params, key=key, digest=digest))
                else:
                    key, digest = db.execute(sa.text("SELECT storage_key, sha256 FROM icons WHERE id = :id"), params).one()
                    db.execute(sa.text("UPDATE icons SET data = :data WHERE id = :id"),
                               dict(params, data=icon_storage.read_icon(key, digest)))

            with op.batch_alter_table("icons", table_kwargs={"sqlite_autoincrement": True}) as batch:
                if to_files:
                    batch.alter_column("storage_key", nullable=False)
                    batch.alter_column("sha256", nullable=False)
                    batch.create_unique_constraint("uq_icons_storage_key", ["storage_key"])
                    batch.drop_column("data")
                else:
                    batch.alter_column("data", nullable=False)
                    batch.drop_constraint("uq_icons_storage_key", type_="unique")
                    batch.drop_column("storage_key")
                    batch.drop_column("sha256")
            if seq is not None:
                # A table rebuild alone would reuse IDs of previously deleted icons.
                db.execute(sa.text("UPDATE sqlite_sequence SET seq = max(seq, :seq) WHERE name = 'icons'"),
                           {"seq": seq})
        staged.pop_all()


def upgrade():
    _convert(True)


def downgrade():
    _convert(False)
