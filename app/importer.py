"""Core import + rollback logic. All writes are transactional and reversible."""
from __future__ import annotations

import json
import secrets
import shutil
import sqlite3
import string
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from .config import ZFEnv
from .inspect import VERSION_FIELDS
from .ledger import add_entry, get_entry, new_entry, update_entry

_AUTHORITIES = '["read","write"]'
_FEATURE = '{"codeLimit":false}'

# szrpa.json fields that represent the runtime/engine version story.
_DOWNGRADE_FIELDS = (
    "runtimeVersion",
    "supportVersion",
    "supportPatch",
    "lastSaveVersion",
    "factoryVersion",
)


def _rid(n: int) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(n))


def _now_ms() -> int:
    return int(datetime.now().timestamp() * 1000)


# ---------------------------------------------------------------------------
# Planning (dry-run, no writes)
# ---------------------------------------------------------------------------
@dataclass
class ImportPlan:
    ok: bool = True
    source: str = ""
    root: str = ""
    user_id: str = ""
    user_name: str = ""
    package_name: str = ""
    application_id: str = ""
    id_regenerated: bool = False
    original_application_id: str = ""
    folder_name: str = ""
    version_changes: dict = field(default_factory=dict)  # field -> {old,new}
    warnings: list = field(default_factory=list)
    error: str = ""

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def _id_exists(env: ZFEnv, application_id: str) -> bool:
    uri = f"file:{env.sqlite_path.as_posix()}?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    try:
        row = con.execute(
            "SELECT 1 FROM application WHERE applicationId=? LIMIT 1", (application_id,)
        ).fetchone()
        return row is not None
    finally:
        con.close()


def plan_import(
    env: ZFEnv,
    inspection,
    user_id: str,
    user_name: str,
    version_overrides: dict,
) -> ImportPlan:
    if not inspection.ok:
        return ImportPlan(ok=False, error=inspection.error or "源包不可用")
    if not user_id:
        return ImportPlan(ok=False, error="未选择 userId")

    plan = ImportPlan(
        source=inspection.source,
        root=inspection.root or "",
        user_id=user_id,
        user_name=user_name,
        package_name=inspection.package_name,
        application_id=inspection.application_id,
        original_application_id=inspection.application_id,
    )
    plan.warnings = list(inspection.warnings)

    # id conflict -> regenerate
    if plan.application_id and _id_exists(env, plan.application_id):
        plan.id_regenerated = True
        plan.application_id = _rid(10)
        plan.warnings.append(
            f"原 applicationId 已存在于数据库,已自动生成新 id: {plan.application_id}"
        )
    if not plan.application_id:
        plan.application_id = _rid(10)
        plan.warnings.append("源包缺少 id,已生成新 id")

    # version changes (only fields the user actually changed)
    for fld in _DOWNGRADE_FIELDS:
        new_val = (version_overrides or {}).get(fld)
        old_val = inspection.versions.get(fld, "")
        if new_val and new_val != old_val:
            plan.version_changes[fld] = {"old": old_val, "new": new_val}
    if plan.version_changes:
        plan.warnings.append(
            "注意:改版本号只是元信息;若组件版本高于目标运行时,仍可能打不开。"
        )

    plan.folder_name = "c_" + _rid(10)
    return plan


# ---------------------------------------------------------------------------
# Execute
# ---------------------------------------------------------------------------
def execute_import(env: ZFEnv, plan: ImportPlan, import_id: str) -> dict:
    """Copy folder, edit szrpa.json, insert 3 rows in one txn, write ledger."""
    env.backups_dir.mkdir(parents=True, exist_ok=True)
    now_ms = _now_ms()

    # 1) full sqlite backup (for nuclear restore)
    backup_path = env.backups_dir / f"sqlite.db.bak-{import_id}"
    shutil.copy2(env.sqlite_path, backup_path)

    # 2) ensure unique folder name (re-check at execution time)
    folder_name = plan.folder_name
    while (env.applications_dir / folder_name).exists():
        folder_name = "c_" + _rid(10)
    dst = env.applications_dir / folder_name
    shutil.copytree(plan.root, dst)
    full_path = str(dst.resolve())

    # 3) edit copied szrpa.json (id + version overrides)
    szrpa_path = dst / "szrpa.json"
    szrpa = json.loads(szrpa_path.read_text(encoding="utf-8"))
    szrpa["id"] = plan.application_id
    for fld, change in plan.version_changes.items():
        szrpa[fld] = change["new"]
    szrpa_path.write_text(
        json.dumps(szrpa, ensure_ascii=False), encoding="utf-8"
    )

    # 4) transactional DB insert
    package_id = f"{now_ms}_{_rid(4)}"
    runtime_version = (
        plan.version_changes.get("runtimeVersion", {}).get("new")
        or szrpa.get("runtimeVersion")
        or ""
    )
    factory_version = (
        plan.version_changes.get("factoryVersion", {}).get("new")
        or szrpa.get("factoryVersion")
        or ""
    )
    app_version = szrpa.get("version", "0.0.1")

    con = sqlite3.connect(env.sqlite_path)
    try:
        c = con.cursor()
        c.execute("BEGIN IMMEDIATE")
        c.execute(
            "INSERT INTO application(applicationId,applicationType,encrypted,"
            "createTime,creatorId,creatorName) VALUES(?,?,?,?,?,?)",
            (plan.application_id, "normal", 0, now_ms, plan.user_id, plan.user_name),
        )
        c.execute(
            "INSERT INTO application_package(packageId,applicationId,applicationVersion,"
            "applicationName,factoryVersion,icon,description,packageLocalFullPath,"
            "lastUpdateTime,lastUpdateBy,runtimeVersion,feature,examId) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                package_id, plan.application_id, app_version, plan.package_name,
                factory_version, "", "", full_path, now_ms, plan.user_id,
                runtime_version, _FEATURE, None,
            ),
        )
        c.execute(
            "INSERT INTO user_application_relation(userId,applicationId,applicationPackageId,"
            "collection,authorities,lastUploadTime,lastDownloadTime,cloudApplicationInfo,"
            "cloudPublishChannelList,cloudPublishRecordList,isCollection,collectionTime,"
            "openApplicationTime) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                plan.user_id, plan.application_id, package_id, None, _AUTHORITIES,
                0, 0,
                json.dumps(
                    {
                        "applicationName": plan.package_name,
                        "applicationDescription": "",
                        "icon": "",
                    },
                    ensure_ascii=False,
                ),
                "[]", "[]", "", 0, now_ms,
            ),
        )
        con.commit()
    except Exception:
        con.rollback()
        # undo the folder copy so we leave nothing behind
        shutil.rmtree(dst, ignore_errors=True)
        raise
    finally:
        con.close()

    # 5) ledger
    entry = new_entry(
        import_id=import_id,
        source=plan.source,
        user_id=plan.user_id,
        user_name=plan.user_name,
        package_name=plan.package_name,
        folder_name=folder_name,
        folder_path=full_path,
        application_id=plan.application_id,
        original_application_id=plan.original_application_id,
        id_regenerated=plan.id_regenerated,
        package_id=package_id,
        version_changes=plan.version_changes,
        db_backup=str(backup_path),
        warnings=plan.warnings,
    )
    add_entry(env.ledger_path, entry)
    return entry


# ---------------------------------------------------------------------------
# Rollback
# ---------------------------------------------------------------------------
def rollback_import(env: ZFEnv, import_id: str) -> dict:
    entry = get_entry(env.ledger_path, import_id)
    if not entry:
        raise ValueError("找不到该导入记录")
    if entry.get("status") == "rolled_back":
        raise ValueError("该导入已回滚过")

    app_id = entry["application_id"]
    user_id = entry["user_id"]
    folder_path = Path(entry["folder_path"])

    deleted = {"user_application_relation": 0, "application_package": 0, "application": 0, "folder": False}

    con = sqlite3.connect(env.sqlite_path)
    try:
        c = con.cursor()
        c.execute("BEGIN IMMEDIATE")
        # only this user's ownership link
        cur = c.execute(
            "DELETE FROM user_application_relation WHERE userId=? AND applicationId=?",
            (user_id, app_id),
        )
        deleted["user_application_relation"] = cur.rowcount
        # global rows only if no other user still references the project
        cur = c.execute(
            "DELETE FROM application_package WHERE applicationId=? AND NOT EXISTS "
            "(SELECT 1 FROM user_application_relation WHERE applicationId=?)",
            (app_id, app_id),
        )
        deleted["application_package"] = cur.rowcount
        cur = c.execute(
            "DELETE FROM application WHERE applicationId=? AND NOT EXISTS "
            "(SELECT 1 FROM user_application_relation WHERE applicationId=?)",
            (app_id, app_id),
        )
        deleted["application"] = cur.rowcount
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

    # remove the folder we created (only if it still lives under applications/)
    try:
        resolved = folder_path.resolve()
        if str(resolved).startswith(str(env.applications_dir.resolve())):
            shutil.rmtree(resolved, ignore_errors=True)
            deleted["folder"] = True
    except Exception:
        pass

    update_entry(env.ledger_path, import_id, {"status": "rolled_back"})
    return {"import_id": import_id, "deleted": deleted}


# ---------------------------------------------------------------------------
# Nuclear restore
# ---------------------------------------------------------------------------
def list_backups(env: ZFEnv) -> list[dict]:
    if not env.backups_dir.exists():
        return []
    out = []
    for p in sorted(env.backups_dir.glob("sqlite.db.bak-*"), reverse=True):
        out.append({"path": str(p), "name": p.name, "size": p.stat().st_size})
    return out


def restore_backup(env: ZFEnv, backup_path: str) -> None:
    src = Path(backup_path).resolve()
    if not str(src).startswith(str(env.backups_dir.resolve())):
        raise ValueError("只允许恢复工具自己的备份文件")
    if not src.exists():
        raise ValueError("备份文件不存在")
    shutil.copy2(src, env.sqlite_path)
