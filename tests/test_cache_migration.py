# 使用标准库 unittest，测试无需额外依赖 pytest。
# ruff: noqa: PT027
import runpy
from io import StringIO
from pathlib import Path
from unittest import TestCase

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations


def migration(revision):
    versions = Path(__file__).parents[1] / "migrations/versions"
    return runpy.run_path(str(next(versions.glob(f"{revision}_*.py"))))


class CacheMigrationTest(TestCase):
    def test_existing_database(self):
        engine = sa.create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with (
            engine.begin() as conn,
            Operations.context(MigrationContext.configure(conn)),
        ):
            migration("33e081945e54")["upgrade"]()
            sql = conn.exec_driver_sql
            sql("INSERT INTO group_config VALUES (1,1,0,0,0,'hello',0,'{}',0,0)")
            for rev in ("afb5fc69c91d", "f65219e033c6", "bfe784d0886d", "c1c52311f8be"):
                migration(rev)["upgrade"]()
            assert sql(
                "SELECT captcha_timeout,captcha_format,captcha_length,badwords_check_mode FROM group_config"
            ).one() == (5, 0, 6, "builtin")
            sql("INSERT INTO sub_admin VALUES (5,1,2),(7,1,2),(9,2,2)")
            step = migration("d45a6f28b301")
            step["upgrade"]()
            assert sql("SELECT id FROM sub_admin ORDER BY id").scalars().all() == [5, 9]
            sql("INSERT INTO sub_admin(group_id,user_id) VALUES (1,3)")
            with self.assertRaises(sa.exc.IntegrityError):
                sql("INSERT INTO sub_admin(group_id,user_id) VALUES (1,2)")
            assert not sa.inspect(conn).get_indexes("group_config")
            step["downgrade"]()
            assert sa.inspect(conn).get_indexes("group_config")
            sql("INSERT INTO sub_admin VALUES (20,1,2)")
            step["upgrade"]()
            assert sql("SELECT count(*) FROM sub_admin").scalar() == 3

    def test_mysql_sql(self):
        output = StringIO()
        context = MigrationContext.configure(
            dialect_name="mysql", opts={"as_sql": True, "output_buffer": output}
        )
        with Operations.context(context):
            step = migration("d45a6f28b301")
            step["upgrade"]()
            step["downgrade"]()
        ddl = output.getvalue()
        assert "CREATE UNIQUE INDEX uq_sub_admin_group_user" in ddl
        assert "DROP INDEX uq_sub_admin_group_user" in ddl
        assert "ALTER COLUMN id" not in ddl
