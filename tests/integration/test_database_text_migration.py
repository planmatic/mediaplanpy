"""
Tests for the VARCHAR(255) -> TEXT change of existing media plan tables (v3.0.16).

They run DDL, so they need a scratch PostgreSQL and use their own variables, never the
MEDIAPLAN_DB_* ones of a real workspace. The user must be a superuser:

    MEDIAPLANPY_TEST_PG_HOST=localhost MEDIAPLANPY_TEST_PG_PORT=5432 \
    MEDIAPLANPY_TEST_PG_USER=postgres MEDIAPLANPY_TEST_PG_PASSWORD=... pytest ...

Each test works in its own schema, dropped afterwards.
"""

import json
import os
import shutil
import subprocess
import uuid
from types import SimpleNamespace

import pytest

from mediaplanpy import cli
from mediaplanpy.models import MediaPlan
from mediaplanpy.storage.database import VARCHAR_TO_TEXT_SQL_PATH, PostgreSQLBackend
from mediaplanpy.workspace import WorkspaceManager

HOST = os.environ.get("MEDIAPLANPY_TEST_PG_HOST")
PORT = int(os.environ.get("MEDIAPLANPY_TEST_PG_PORT", "5432"))
USER = os.environ.get("MEDIAPLANPY_TEST_PG_USER", "postgres")
DATABASE = os.environ.get("MEDIAPLANPY_TEST_PG_DATABASE", "postgres")

needs_postgres = pytest.mark.skipif(not HOST, reason="Set MEDIAPLANPY_TEST_PG_HOST")


def test_sql_file_ships_with_package():
    script = VARCHAR_TO_TEXT_SQL_PATH.read_text(encoding="utf-8")
    assert script.count("\nDO $$") == 1
    assert script.rstrip().endswith("END $$;")
    assert VARCHAR_TO_TEXT_SQL_PATH.with_name("media_plans_varchar_check.sql").is_file()


def backend_for(schema, user=USER):
    return PostgreSQLBackend({"database": {
        "enabled": True, "host": HOST, "port": PORT, "database": DATABASE, "schema": schema,
        "table_name": "media_plans", "username": user, "ssl": False,
        "password_env_var": "MEDIAPLANPY_TEST_PG_PASSWORD",
    }})


def run(sql, params=None):
    with backend_for("public").connect() as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql, params)
            return cursor.fetchall() if cursor.description else None


@pytest.fixture
def old_table():
    """A table as created before v3.0.14, in its own schema, with a non-superuser role."""
    schema = f"mp_test_{uuid.uuid4().hex[:8]}"
    role = f"{schema}_role"
    run(f"CREATE SCHEMA {schema}; CREATE ROLE {role} LOGIN; GRANT USAGE ON SCHEMA {schema} TO {role}")
    backend = backend_for(schema)
    backend.create_table()
    text_columns = [name for name, sql_type in backend.get_table_schema() if sql_type.startswith("TEXT")]
    for column in text_columns:
        run(f"ALTER TABLE {schema}.media_plans ALTER COLUMN {column} TYPE VARCHAR(255)")
    yield SimpleNamespace(schema=schema, role=role, backend=backend, text_columns=text_columns)
    run(f"DROP SCHEMA {schema} CASCADE; DROP OWNED BY {role}; DROP ROLE {role}")


def add_views(schema, role):
    run(f"""
        CREATE VIEW {schema}.v_pacing WITH (security_barrier=true) AS
            SELECT campaign_id, lineitem_channel, count(*) AS n FROM {schema}.media_plans GROUP BY 1, 2;
        COMMENT ON VIEW {schema}.v_pacing IS 'pacing';
        ALTER VIEW {schema}.v_pacing OWNER TO {role};
        GRANT SELECT ON {schema}.media_plans TO {role};
        GRANT SELECT ON {schema}.v_pacing TO PUBLIC;
        CREATE VIEW {schema}.v_nested AS SELECT campaign_id, n FROM {schema}.v_pacing;
        CREATE MATERIALIZED VIEW {schema}.m_plans AS SELECT meta_id FROM {schema}.media_plans;
        CREATE INDEX m_plans_idx ON {schema}.m_plans (meta_id);
    """)


def views(schema):
    return run("""
        SELECT c.relname, c.relkind::text, pg_get_viewdef(c.oid), pg_get_userbyid(c.relowner)::text,
               c.reloptions, obj_description(c.oid, 'pg_class'),
               has_table_privilege('public', c.oid, 'SELECT'),
               ARRAY(SELECT pg_get_indexdef(indexrelid) FROM pg_index WHERE indrelid = c.oid)
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = %s AND c.relkind IN ('v', 'm') ORDER BY 1
    """, (schema,))


@needs_postgres
class TestVarcharToText:

    def test_new_table_needs_nothing(self, old_table):
        run(f"DROP TABLE {old_table.schema}.media_plans")
        old_table.backend.create_table()
        assert old_table.backend.get_varchar_columns() == []

    def test_changes_columns_keeps_views_and_can_rerun(self, old_table):
        add_views(old_table.schema, old_table.role)
        before = views(old_table.schema)
        assert len(before) == 3

        result = old_table.backend.migrate_varchar_to_text()

        assert result == {"success": True, "columns_changed": len(old_table.text_columns), "errors": []}
        assert old_table.backend.get_varchar_columns() == []
        assert views(old_table.schema) == before
        # Only the by-design VARCHAR columns are left
        left = run("SELECT column_name FROM information_schema.columns WHERE table_schema = %s "
                   "AND table_name = 'media_plans' AND data_type = 'character varying' ORDER BY 1",
                   (old_table.schema,))
        assert left == [("workspace_id",), ("workspace_name",)]

        again = old_table.backend.migrate_varchar_to_text()
        assert again == {"success": True, "columns_changed": 0, "errors": []}
        assert views(old_table.schema) == before

    def test_unsupported_view_changes_nothing(self, old_table):
        add_views(old_table.schema, old_table.role)
        run(f"GRANT SELECT (n) ON {old_table.schema}.v_nested TO {old_table.role}")
        before = views(old_table.schema)

        result = old_table.backend.migrate_varchar_to_text()

        assert not result["success"]
        assert "v_nested" in result["errors"][0]
        assert len(old_table.backend.get_varchar_columns()) == len(old_table.text_columns)
        assert views(old_table.schema) == before

    def test_not_owner_points_to_sql_file(self, old_table):
        run(f"GRANT ALL ON {old_table.schema}.media_plans TO {old_table.role}")

        result = backend_for(old_table.schema, old_table.role).migrate_varchar_to_text()

        assert not result["success"]
        assert "must be owner" in result["errors"][0]
        assert str(VARCHAR_TO_TEXT_SQL_PATH) in result["errors"][0]
        assert len(old_table.backend.get_varchar_columns()) == len(old_table.text_columns)

    @pytest.mark.skipif(not shutil.which("psql"), reason="psql not installed")
    def test_sql_file_with_psql(self, old_table):
        add_views(old_table.schema, old_table.role)
        before = views(old_table.schema)
        psql = ["psql", "-h", HOST, "-p", str(PORT), "-U", USER, "-d", DATABASE,
                "-v", f"schema={old_table.schema}", "-f"]
        command = [*psql, str(VARCHAR_TO_TEXT_SQL_PATH)]
        check = [*psql, str(VARCHAR_TO_TEXT_SQL_PATH.with_name("media_plans_varchar_check.sql")), "-At"]
        env = {**os.environ, "PGPASSWORD": os.environ.get("MEDIAPLANPY_TEST_PG_PASSWORD", "")}

        checked = subprocess.run(check, capture_output=True, text=True, env=env)
        assert checked.returncode == 0, checked.stderr
        assert f"character varying|{len(old_table.text_columns) + 2}" in checked.stdout
        assert all(f"{old_table.schema}.{view}|" in checked.stdout for view in ("v_pacing", "v_nested", "m_plans"))

        first = subprocess.run(command, capture_output=True, text=True, env=env)
        assert first.returncode == 0, first.stderr
        assert "3 view(s) restored" in first.stderr
        assert old_table.backend.get_varchar_columns() == []
        assert views(old_table.schema) == before

        checked = subprocess.run(check, capture_output=True, text=True, env=env)
        assert f"character varying|2\ntext|{len(old_table.text_columns)}" in checked.stdout

        second = subprocess.run(command, capture_output=True, text=True, env=env)
        assert second.returncode == 0, second.stderr
        assert "already migrated" in second.stderr


@needs_postgres
class TestWorkspaceUpgrade:

    @pytest.fixture
    def workspace(self, old_table, tmp_path, monkeypatch):
        """A v3.0 workspace holding one plan too long for the old table."""
        monkeypatch.setenv("MEDIAPLANPY_TEST_PG_PASSWORD", os.environ.get("MEDIAPLANPY_TEST_PG_PASSWORD", "x"))
        config = {
            "workspace_id": "ws_text", "workspace_name": "Text", "workspace_status": "active",
            "environment": "development",
            "workspace_settings": {"schema_version": "3.0", "last_upgraded": "2026-01-01",
                                   "sdk_version_required": "3.0.0"},
            "storage": {"mode": "local", "local": {"base_path": str(tmp_path), "create_if_missing": True}},
            "database": old_table.backend.config["database"],
        }
        path = tmp_path / "ws_text_settings.json"
        path.write_text(json.dumps(config))
        manager = WorkspaceManager(str(path))
        manager.load()
        plan = MediaPlan.create(created_by="a@b.c", campaign_name="Long", campaign_objective="x" * 480,
                                campaign_start_date="2026-01-01", campaign_end_date="2026-02-01",
                                campaign_budget=100, workspace_manager=manager)
        plan.create_lineitem({"name": "LI", "cost_total": 100})
        plan.save(manager)
        return manager

    def rows(self, old_table):
        return run(f"SELECT count(*) FROM {old_table.schema}.media_plans")[0][0]

    def test_dry_run_reports_and_changes_nothing(self, workspace, old_table):
        result = workspace.upgrade_workspace(dry_run=True)
        assert result["database_upgrade_needed"] is True
        assert result["database_columns_needed"] is False
        assert result["database_text_columns_needed"] == len(old_table.text_columns)
        assert "Database table" not in result["backup_info"]
        assert len(old_table.backend.get_varchar_columns()) == len(old_table.text_columns)

    def test_execute_then_rerun(self, workspace, old_table):
        assert self.rows(old_table) == 0  # the plan did not fit
        add_views(old_table.schema, old_table.role)

        result = workspace.upgrade_workspace()
        assert result["errors"] == []
        assert result["database_upgraded"] is True
        assert result["database_result"]["text_columns_changed"] == len(old_table.text_columns)
        assert self.rows(old_table) == 1  # re-saved during the upgrade

        again = workspace.upgrade_workspace()
        assert again["errors"] == []
        assert again["database_upgraded"] is False
        assert self.rows(old_table) == 1

    def test_v2_table_gets_columns_and_text(self, workspace, old_table):
        run(f"ALTER TABLE {old_table.schema}.media_plans DROP COLUMN campaign_kpi_name1")
        result = workspace.upgrade_workspace()
        assert result["errors"] == []
        assert result["database_result"]["columns_added"] == 1
        assert result["database_result"]["text_columns_changed"] == len(old_table.text_columns) - 1

    def test_cli_exit_code_and_output(self, workspace, old_table, monkeypatch, capsys):
        monkeypatch.setattr(cli.WorkspaceManager, "load",
                            lambda self, **kwargs: self.__dict__.update(workspace.__dict__))
        args = SimpleNamespace(workspace_id="ws_text", execute=False)
        assert cli.handle_workspace_upgrade(args) == 0
        assert f"Change {len(old_table.text_columns)} columns from VARCHAR to TEXT" in capsys.readouterr().out

        args.execute = True
        add_views(old_table.schema, old_table.role)
        run(f"GRANT SELECT (n) ON {old_table.schema}.v_nested TO {old_table.role}")
        assert cli.handle_workspace_upgrade(args) == 1
        out = capsys.readouterr().out
        assert "ERROR:" in out and "Upgrade Complete" not in out

        run(f"REVOKE SELECT (n) ON {old_table.schema}.v_nested FROM {old_table.role}")
        assert cli.handle_workspace_upgrade(args) == 0
        assert f"Changed {len(old_table.text_columns)} columns" in capsys.readouterr().out
