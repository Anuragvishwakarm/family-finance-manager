"""
Gives the restricted runtime database user ("ffm_app") access to the tables.

Migrations run as the table owner ("ffm_owner"). The API runs as "ffm_app",
which is NOT the owner, so PostgreSQL Row-Level Security always applies to it.
After every migrate we re-grant read/write rights on all tables to ffm_app.
"""

import logging

from django.conf import settings
from django.db import connections

logger = logging.getLogger(__name__)


def grant_app_role(sender, using="default", **kwargs):
    if getattr(sender, "label", None) != "core":
        return  # post_migrate fires once per app; we only need to do it once
    connection = connections[using]
    if connection.vendor != "postgresql":
        return
    role = settings.DB_APP_ROLE
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [role])
        if cursor.fetchone() is None:
            logger.warning("Database role %s does not exist; skipping grants.", role)
            return
        if connection.settings_dict["USER"] == role:
            return  # running as the app role itself; nothing to grant
        quoted = connection.ops.quote_name(role)
        cursor.execute(f"GRANT USAGE ON SCHEMA public TO {quoted}")
        cursor.execute(
            f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {quoted}"
        )
        cursor.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {quoted}")
        # Audit tables are append-only for the app: no UPDATE, no DELETE.
        for table in getattr(settings, "APPEND_ONLY_TABLES", []):
            cursor.execute("SELECT to_regclass(%s)", [table])
            if cursor.fetchone()[0] is not None:
                cursor.execute(
                    f"REVOKE UPDATE, DELETE, TRUNCATE ON {connection.ops.quote_name(table)} "
                    f"FROM {quoted}"
                )
