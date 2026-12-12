"""Post thumbnail choices and reusable icons.

Revision ID: 982bf9107dce
Revises: 7e9a1c2d4f60
"""
from alembic import op
import sqlalchemy as sa

revision = "982bf9107dce"
down_revision = "7e9a1c2d4f60"
branch_labels = depends_on = None


def upgrade():
    op.add_column("posts", sa.Column("thumbnail_source", sa.String(2054), nullable=True))
    op.create_table(
        "icons",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("mime_type", sa.String(32), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sqlite_autoincrement=True,
    )


def downgrade():
    op.drop_table("icons")
    op.drop_column("posts", "thumbnail_source")
