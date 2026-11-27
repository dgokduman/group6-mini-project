"""Favorite table, a paper that a user saved, with an optional note.

A user can save the same paper only once (unique user_id + paper_id).
If the user gets deleted, their favorites are deleted too.
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.paper import Paper

if TYPE_CHECKING:
    from app.models.user import User


class Favorite(db.Model):
    """A saved paper."""

    __tablename__ = "favorites"
    __table_args__ = (UniqueConstraint("user_id", "paper_id", name="uq_favorites_user_paper"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    paper_id: Mapped[str] = mapped_column(ForeignKey("papers.id"))
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="favorites")
    # we almost always show the paper together with the favorite, so load it right away
    paper: Mapped[Paper] = relationship(lazy="joined")

    def __repr__(self) -> str:
        return f"<Favorite id={self.id} user={self.user_id} paper={self.paper_id}>"
