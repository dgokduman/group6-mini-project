"""Paper table, a local copy of papers we got from OpenAlex.

We save a paper the first time someone looks at it or adds it to favorites,
so we don't have to ask OpenAlex again every time (OpenAlex has a daily budget).
The id is the OpenAlex id, e.g. "W1981616524".
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db


class Paper(db.Model):
    """A paper from OpenAlex."""

    __tablename__ = "papers"

    # short openalex id, like "W1981616524" (not the full https://openalex.org/... url)
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    publication_year: Mapped[int | None] = mapped_column(Integer)
    doi: Mapped[str | None] = mapped_column(String(255))
    cited_by_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    open_access_url: Mapped[str | None] = mapped_column(Text)
    # list of author names, only the first few
    authors: Mapped[list[str]] = mapped_column(JSON, default=list)
    # when we last got this paper from openalex, so we can refresh old ones later
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self) -> str:
        return f"<Paper {self.id} {self.title[:40]!r}>"
