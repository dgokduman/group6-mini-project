"""Password hashing and permission checks.

Passwords are hashed with Argon2id. Every hash has its own random salt and
the settings inside it, e.g. $argon2id$v=19$m=19456,t=2,p=1$<salt>$<hash>.
We use the minimum settings from the OWASP password storage cheat sheet
(19 MiB memory, 2 iterations). The default uses 64 MiB per hash, which is a lot
for a small Cloud Run instance.

admin_required and ensure_self_or_admin are used in the endpoints on top of
the JWT check. The user is loaded from the database on every request, so if
someone gets deleted or their role changes it works straight away.
"""

from functools import wraps

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from flask_jwt_extended import current_user, verify_jwt_in_request
from flask_smorest import abort

_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)

# when the email doesn't exist we still verify against this dummy hash, so
# "wrong email" and "wrong password" take the same time. otherwise you could
# guess which emails are registered by timing the login
_DUMMY_HASH = _hasher.hash("timing-attack-dummy-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    """True if the hash was made with older settings."""
    return _hasher.check_needs_rehash(password_hash)


def burn_verify_time(password: str) -> None:
    """Takes as long as a real check (see _DUMMY_HASH)."""
    verify_password(_DUMMY_HASH, password)


def admin_required(view):
    """Decorator: needs a valid token and the admin role (401 / 403 otherwise)."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        verify_jwt_in_request()
        if not current_user.is_admin:
            abort(403, message="Admin role required.")
        return view(*args, **kwargs)

    return wrapper


def ensure_self_or_admin(user_id: int) -> None:
    """403 unless the caller is that user or an admin.

    Call this before looking up the user. That way a normal user gets 403 for
    every other id, whether it exists or not, and can't find out which ids exist.
    """
    if current_user.id != user_id and not current_user.is_admin:
        abort(403, message="You can only access your own account.")
