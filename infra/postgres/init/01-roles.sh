#!/bin/bash
# Runs once, the first time the Postgres container starts with an empty volume.
#
# Creates two database users (design risk R1):
#   ffm_owner - owns the database and tables; used ONLY to run migrations.
#   ffm_app   - what the API and Celery use. Not the owner, not a superuser,
#               no BYPASSRLS, so Row-Level Security always applies to it.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<-SQL
  CREATE ROLE ffm_owner LOGIN PASSWORD '${FFM_OWNER_PASSWORD}' CREATEDB NOSUPERUSER NOBYPASSRLS;
  CREATE ROLE ffm_app   LOGIN PASSWORD '${FFM_APP_PASSWORD}' NOSUPERUSER NOBYPASSRLS NOCREATEDB;
  -- Lets the owner "SET ROLE ffm_app" in the test suite to test as the app.
  GRANT ffm_app TO ffm_owner;
  CREATE DATABASE ${FFM_DB_NAME} OWNER ffm_owner;
SQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "${FFM_DB_NAME}" <<-SQL
  REVOKE ALL ON SCHEMA public FROM PUBLIC;
  GRANT USAGE ON SCHEMA public TO ffm_app;
  -- Tables created later by ffm_owner are automatically readable/writable by ffm_app.
  ALTER DEFAULT PRIVILEGES FOR ROLE ffm_owner IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO ffm_app;
  ALTER DEFAULT PRIVILEGES FOR ROLE ffm_owner IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO ffm_app;
SQL
