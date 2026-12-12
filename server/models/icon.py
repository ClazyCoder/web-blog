"""Reusable post icons live separately from temporary Markdown attachments."""

from sqlalchemy import Column, Integer, String, UniqueConstraint

from .base import Base


def icon_url(icon_id: int) -> str:
    return f"/api/icons/{icon_id}/file"


class Icon(Base):
    __tablename__ = "icons"
    __table_args__ = (UniqueConstraint("storage_key", name="uq_icons_storage_key"),
                      {"sqlite_autoincrement": True})

    id = Column(Integer, primary_key=True)
    name = Column(String(80), nullable=False)
    mime_type = Column(String(32), nullable=False)
    storage_key = Column(String(36), nullable=False)
    sha256 = Column(String(64), nullable=False)

    @property
    def url(self) -> str:
        return icon_url(self.id)
