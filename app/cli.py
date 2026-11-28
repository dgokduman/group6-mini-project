"""Extra flask commands.

flask users promote someone@example.com    -> makes that user an admin
flask seed                                 -> demo users + favorites for the video

seed makes three accounts (one public, one private, one admin) and gives them
favorites. The papers come from one real OpenAlex search, so they are real
papers and they end up in our cache. Running it again doesn't make duplicates,
users and favorites that already exist are skipped.
The password is asked for (or given with --password), it's never in the code.
"""

import click
from flask import Flask
from sqlalchemy import select

from app.extensions import db
from app.models import ROLE_ADMIN, ROLE_USER, Favorite, User
from app.security import hash_password
from app.services.papers import get_or_fetch_paper, search_papers

# (email, name, role, is_private, how many favorites)
DEMO_USERS = [
    ("alice@example.com", "Alice (public)", ROLE_USER, False, 3),
    ("bob@example.com", "Bob (private)", ROLE_USER, True, 2),
    ("admin@example.com", "Admin", ROLE_ADMIN, False, 0),
]

DEMO_NOTES = [
    "Good overview, use it in the introduction.",
    "Check the evaluation section again.",
    "Cited a lot, read the related work.",
]


def _get_or_create_user(email: str, name: str, role: str, is_private: bool, password: str) -> bool:
    """Create the demo user. Returns False if the email already exists (nothing is changed then)."""
    if db.session.scalar(select(User).where(User.email == email)):
        return False
    db.session.add(
        User(email=email, name=name, role=role, is_private=is_private, password_hash=hash_password(password))
    )
    return True


def register_cli(app: Flask) -> None:
    """Add the commands above to the flask CLI (called from create_app)."""

    @app.cli.group()
    def users():
        """Manage user accounts."""

    @users.command("promote")
    @click.argument("email")
    def promote(email: str):
        """Make the user with EMAIL an admin."""
        user = db.session.scalar(select(User).where(User.email == email.lower()))
        if user is None:
            raise click.ClickException(f"No user with email {email}")
        user.role = ROLE_ADMIN
        db.session.commit()
        click.echo(f"{user.email} is now an admin.")

    @app.cli.command("seed")
    @click.option("--password", prompt=True, hide_input=True, help="Password for all demo accounts.")
    @click.option(
        "--query", default="cloud computing", show_default=True, help="OpenAlex search for the papers."
    )
    def seed(password: str, query: str):
        """Create demo users (public, private, admin) with favorites."""
        if len(password) < 8:
            raise click.ClickException("Password must be at least 8 characters.")

        needed = max(count for *_, count in DEMO_USERS)
        # one OpenAlex call for all papers, they get saved in the cache
        papers, _total = search_papers(query, page=1, per_page=needed)
        if len(papers) < needed:
            raise click.ClickException(f"OpenAlex found only {len(papers)} papers for {query!r}.")

        for email, name, role, is_private, _count in DEMO_USERS:
            created = _get_or_create_user(email, name, role, is_private, password)
            status = "created" if created else "exists "
            visibility = "private" if is_private else "public"
            click.echo(f"{status}  {email}  ({role}, {visibility})")
        db.session.commit()

        added = 0
        for email, *_rest, count in DEMO_USERS:
            user = db.session.scalar(select(User).where(User.email == email))
            for index, fields in enumerate(papers[:count]):
                paper = get_or_fetch_paper(fields["id"])  # from the cache, no extra api call
                exists = db.session.scalar(
                    select(Favorite).where(Favorite.user_id == user.id, Favorite.paper_id == paper.id)
                )
                if exists is None:
                    db.session.add(Favorite(user_id=user.id, paper_id=paper.id, note=DEMO_NOTES[index]))
                    added += 1
        db.session.commit()
        click.echo(f"{added} favorites added.")
