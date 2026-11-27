"""create users table + give app_rw access

Revision ID: 0001
Revises:
Create Date: 2026-11-26

Migrations run as app_owner (owns the tables). The API runs as app_rw which
can only select/insert/update/delete, not create/alter/drop. See db/roles.sql.
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# only runs on postgres and only if app_rw exists (not the case in the sqlite
# tests). ALTER DEFAULT PRIVILEGES means tables from later migrations get the
# same grants automatically, so we don't have to repeat this every time.
GRANT_RUNTIME_ROLE = """
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_rw') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO app_rw;
        GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO app_rw;
        ALTER DEFAULT PRIVILEGES IN SCHEMA public
            GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_rw;
        ALTER DEFAULT PRIVILEGES IN SCHEMA public
            GRANT USAGE, SELECT ON SEQUENCES TO app_rw;
        -- the api doesn't need the alembic table
        REVOKE ALL ON alembic_version FROM app_rw;
    END IF;
END
$$;
"""


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=20), server_default="user", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("role IN ('user', 'admin')", name="ck_users_role"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    if op.get_bind().dialect.name == "postgresql":
        op.execute(GRANT_RUNTIME_ROLE)


def downgrade():
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
