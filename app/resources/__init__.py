"""All the endpoint blueprints.

New resource = make a blueprint in this folder and add it to BLUEPRINTS.
"""

from app.resources import auth, favorites, health, me, papers, users

BLUEPRINTS = [health.blp, auth.blp, me.blp, users.blp, papers.blp, favorites.blp]
