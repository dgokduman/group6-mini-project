"""Extra flask commands.

flask users promote someone@example.com    -> makes that user an admin
"""

import click
from flask import Flask
from sqlalchemy import select

from app.extensions import db
from app.models import ROLE_ADMIN, User


def register_cli(app: Flask) -> None:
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
