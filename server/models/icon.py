"""Reusable post icons live separately from temporary Markdown attachments."""

from sqlalchemy import Column, Integer, LargeBinary, String

from .base import Base


def icon_url(icon_id: int) -> str:
    return f"/api/icons/{icon_id}/file"


class Icon(Base):
    __tablename__ = "icons"
    __table_args__ = {"sqlite_autoincrement": True}

    id = Column(Integer, primary_key=True)
    name = Column(String(80), nullable=False)
    mime_type = Column(String(32), nullable=False)
    data = Column(LargeBinary, nullable=False)

    @property
    def url(self) -> str:
        return icon_url(self.id)
