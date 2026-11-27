"""Flask extensions.

They are created here without an app and connected to it later in create_app.
This way models and endpoints can import db/limiter without circular imports.
"""

from flask_jwt_extended import JWTManager
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
migrate = Migrate()
jwt = JWTManager()

# rate limit per client IP. memory storage = per instance, fine for us
limiter = Limiter(get_remote_address, storage_uri="memory://")
