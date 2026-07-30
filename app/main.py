"""Z-Factory Importer — small web tool to import external RPA flows.

Writes to Z-Factory's sqlite.db are only allowed when the designer is closed,
are wrapped in a transaction, and are always reversible via the ledger.
"""
from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import load_env
from .importer import (
    execute_import,
    list_backups,
    plan_import,
    restore_backup,
    rollback_import,
)
from .inspect import inspect_source
from .ledger import list_entries
from .models import ImportRequest, InspectRequest, RestoreRequest, RollbackRequest
from .users import designer_running, list_users, mark_current
from .version import detect_current_version
from .zf_rpc import current_login_status

STATIC_DIR = Path(__file__).parent / "static"


def create_app() -> FastAPI:
    env = load_env()
    app = FastAPI(title="Z-Factory Importer", version="0.1.0")
    app.state.env = env
    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    def require_closed() -> None:
        """DB writes are only safe when the designer is not running."""
        if designer_running():
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "DESIGNER_RUNNING",
                    "error": "检测到 Z-Factory 正在运行。请先完全退出设计器(含托盘),再进行写入操作,否则可能被回写覆盖。",
                },
            )

    @app.get("/")
    async def index():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/env")
    async def api_env():
        return {
            "data_dir": str(env.data_dir),
            "found": env.exists(),
            "designer_running": designer_running(),
            "ledger_path": str(env.ledger_path),
            "backups_dir": str(env.backups_dir),
            "current_login": current_login_status(env),
        }

    @app.get("/api/users")
    async def api_users():
        users = list_users(env)
        mark_current(env, users)
        return {"users": [u.to_dict() for u in users]}

    @app.get("/api/current-version")
    async def api_current_version():
        return detect_current_version(env)

    @app.post("/api/inspect")
    async def api_inspect(req: InspectRequest):
        return inspect_source(req.source).to_dict()

    @app.post("/api/preview")
    async def api_preview(req: ImportRequest):
        inspection = inspect_source(req.source)
        if not inspection.ok:
            return {"ok": False, "error": inspection.error}
        plan = plan_import(env, inspection, req.user_id, req.user_name, req.versions)
        return plan.to_dict()

    @app.post("/api/import")
    async def api_import(req: ImportRequest):
        require_closed()
        if not env.exists():
            raise HTTPException(503, detail={"code": "NO_ZFACTORY", "error": "未找到 Z-Factory 数据目录"})
        inspection = inspect_source(req.source)
        if not inspection.ok:
            raise HTTPException(400, detail={"code": "BAD_SOURCE", "error": inspection.error})
        plan = plan_import(env, inspection, req.user_id, req.user_name, req.versions)
        if not plan.ok:
            raise HTTPException(400, detail={"code": "PLAN_FAILED", "error": plan.error})
        import_id = uuid.uuid4().hex
        entry = execute_import(env, plan, import_id)
        return entry

    @app.get("/api/history")
    async def api_history():
        return {"entries": list_entries(env.ledger_path)}

    @app.post("/api/rollback")
    async def api_rollback(req: RollbackRequest):
        require_closed()
        try:
            return rollback_import(env, req.import_id)
        except ValueError as exc:
            raise HTTPException(400, detail={"code": "ROLLBACK_FAILED", "error": str(exc)})

    @app.get("/api/backups")
    async def api_backups():
        return {"backups": list_backups(env)}

    @app.post("/api/restore")
    async def api_restore(req: RestoreRequest):
        require_closed()
        try:
            restore_backup(env, req.path)
            return {"ok": True}
        except ValueError as exc:
            raise HTTPException(400, detail={"code": "RESTORE_FAILED", "error": str(exc)})

    return app


app = create_app()
