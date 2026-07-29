import sqlite3

from app.importer import execute_import, plan_import, rollback_import
from app.inspect import inspect_source
from .conftest import make_project


def _count(con, table, where="", args=()):
    row = con.execute(f"SELECT COUNT(*) FROM {table} {where}", args).fetchone()
    return row[0]


def test_plan_regenerates_id_on_conflict(zenv, tmp_path):
    # pre-seed the id so plan must regenerate
    con = sqlite3.connect(zenv.sqlite_path)
    con.execute(
        "INSERT INTO application(applicationId,applicationType,encrypted,createTime,creatorId,creatorName)"
        "VALUES('AID1','normal',0,0,'100001','test_user')"
    )
    con.commit()
    con.close()

    root = make_project(tmp_path)  # id=AID1
    insp = inspect_source(str(root))
    plan = plan_import(zenv, insp, "100001", "test_user", {})
    assert plan.ok
    assert plan.id_regenerated is True
    assert plan.application_id != "AID1"
    assert plan.original_application_id == "AID1"


def test_plan_records_version_downgrade(zenv, tmp_path):
    root = make_project(tmp_path)
    insp = inspect_source(str(root))
    plan = plan_import(
        zenv, insp, "100001", "test_user",
        {"runtimeVersion": "7.1.0.5", "supportVersion": "7.1.0"},
    )
    assert "runtimeVersion" in plan.version_changes
    assert plan.version_changes["runtimeVersion"]["new"] == "7.1.0.5"
    assert "supportVersion" in plan.version_changes


def test_execute_then_rollback_roundtrip(zenv, tmp_path):
    root = make_project(tmp_path)
    insp = inspect_source(str(root))
    plan = plan_import(zenv, insp, "100001", "test_user", {"runtimeVersion": "7.1.0.5"})
    entry = execute_import(zenv, plan, "imp-1")

    # rows inserted
    con = sqlite3.connect(zenv.sqlite_path)
    assert _count(con, "application", "WHERE applicationId=?", (plan.application_id,)) == 1
    assert _count(con, "application_package", "WHERE applicationId=?", (plan.application_id,)) == 1
    assert _count(con, "user_application_relation", "WHERE userId='100001'") == 1
    # folder created
    assert (zenv.applications_dir / plan.folder_name).exists()
    # szrpa.json rewritten with new id + runtimeVersion
    import json
    sz = json.loads((zenv.applications_dir / plan.folder_name / "szrpa.json").read_text("utf-8"))
    assert sz["id"] == plan.application_id
    assert sz["runtimeVersion"] == "7.1.0.5"
    con.close()

    # backup created
    assert entry["db_backup"] and __import__("pathlib").Path(entry["db_backup"]).exists()

    # rollback
    res = rollback_import(zenv, "imp-1")
    assert res["deleted"]["folder"] is True
    con = sqlite3.connect(zenv.sqlite_path)
    assert _count(con, "application", "WHERE applicationId=?", (plan.application_id,)) == 0
    assert _count(con, "application_package", "WHERE applicationId=?", (plan.application_id,)) == 0
    assert _count(con, "user_application_relation", "WHERE userId='100001'") == 0
    assert not (zenv.applications_dir / plan.folder_name).exists()
    con.close()


def test_rollback_only_removes_own_user_row(zenv, tmp_path):
    """Shared applicationId: rolling back one user must not nuke the other."""
    root = make_project(tmp_path)
    insp = inspect_source(str(root))
    plan = plan_import(zenv, insp, "100001", "test_user", {})
    execute_import(zenv, plan, "imp-A")

    # second user attaches to the SAME applicationId manually
    con = sqlite3.connect(zenv.sqlite_path)
    con.execute(
        "INSERT INTO user_application_relation(userId,applicationId,applicationPackageId,authorities)"
        "VALUES('999999', ?, 'pkg2', '[\"read\",\"write\"]')",
        (plan.application_id,),
    )
    con.commit()
    con.close()

    rollback_import(zenv, "imp-A")
    con = sqlite3.connect(zenv.sqlite_path)
    # 100001 gone, 999999 still owns it, global rows preserved
    assert _count(con, "user_application_relation", "WHERE userId='100001'") == 0
    assert _count(con, "user_application_relation", "WHERE userId='999999'") == 1
    assert _count(con, "application", "WHERE applicationId=?", (plan.application_id,)) == 1
    con.close()
