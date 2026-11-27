-- Database roles. Run this once per database as the admin user (postgres).
--
--   app_owner: owns the tables, only used for migrations
--   app_rw:    what the API uses. can read/write rows but can't
--              create, alter, drop or truncate tables
--
-- The table grants for app_rw are in the migrations (0001), because only
-- the owner of a table (app_owner) can grant on it.
--
-- Passwords are passed in as psql variables so they're not in this file:
--   psql "<connection>" -v ON_ERROR_STOP=1 -v db_name=app \
--        -v app_owner_password=... -v app_rw_password=... -f db/roles.sql
--
-- Running it twice is fine, the roles are only created if they don't exist.

SELECT format('CREATE ROLE app_owner LOGIN PASSWORD %L', :'app_owner_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app_owner')
\gexec

SELECT format('CREATE ROLE app_rw LOGIN PASSWORD %L', :'app_rw_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app_rw')
\gexec

-- only these roles can connect to the app database
REVOKE ALL ON DATABASE :"db_name" FROM PUBLIC;
GRANT CONNECT, TEMPORARY ON DATABASE :"db_name" TO app_owner;
GRANT CONNECT ON DATABASE :"db_name" TO app_rw;

-- only app_owner can create tables
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO app_owner;
GRANT USAGE ON SCHEMA public TO app_rw;
