"""All the endpoint blueprints.

New resource = make a blueprint in this folder and add it to BLUEPRINTS.
"""

from app.resources import auth, health, users

BLUEPRINTS = [health.blp, auth.blp, users.blp]
