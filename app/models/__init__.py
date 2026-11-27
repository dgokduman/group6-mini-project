"""Database models.

Every model has to be imported here, otherwise flask db migrate won't see it.
"""

from app.models.paper import Paper
from app.models.user import ROLE_ADMIN, ROLE_USER, ROLES, User

__all__ = ["User", "Paper", "ROLE_ADMIN", "ROLE_USER", "ROLES"]
