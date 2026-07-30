"""Read Z-Factory accounts/users and runtime state (read-only)."""
from __future__ import annotations

import sqlite3
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from .config import ZFEnv


@dataclass
class UserInfo:
    user_id: str
    name: str = ""
    project_count: int = 0
    last_active_ms: Optional[int] = None
    logged_in_here: bool = False
    is_current: bool = False

    def to_dict(self) -> dict:
        return {
            "user_id": self.user_id,
            "name": self.name or "(未知)",
            "project_count": self.project_count,
            "last_active": _ms(self.last_active_ms),
            "logged_in_here": self.logged_in_here,
            "is_current": self.is_current,
        }


def _ms(ms: Optional[int]) -> Optional[str]:
    if not ms:
        return None
    try:
        return datetime.fromtimestamp(ms / 1000).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return None


def _connect(env: ZFEnv) -> sqlite3.Connection:
    uri = f"file:{env.sqlite_path.as_posix()}?mode=ro"
    return sqlite3.connect(uri, uri=True)


def list_users(env: ZFEnv) -> list[UserInfo]:
    """Union of users that own projects locally + users that logged in here."""
    by_id: dict[str, UserInfo] = {}

    # names from application.creatorId/creatorName (most reliable)
    try:
        con = _connect(env)
        con.row_factory = sqlite3.Row
        for r in con.execute(
            "SELECT creatorId AS uid, creatorName AS name, MAX(createTime) AS t "
            "FROM application WHERE creatorId IS NOT NULL AND creatorId <> '' "
            "GROUP BY creatorId, creatorName"
        ):
            u = by_id.setdefault(r["uid"], UserInfo(user_id=r["uid"]))
            if r["name"]:
                u.name = r["name"]
            if r["t"]:
                u.last_active_ms = max(u.last_active_ms or 0, r["t"])
        # supplement names from tag
        for r in con.execute(
            "SELECT userId AS uid, userName AS name FROM tag "
            "WHERE userId IS NOT NULL AND userName IS NOT NULL AND userName <> ''"
        ):
            u = by_id.setdefault(r["uid"], UserInfo(user_id=r["uid"]))
            if not u.name:
                u.name = r["name"]
        # project counts + last open time per user
        for r in con.execute(
            "SELECT userId AS uid, COUNT(*) AS n, MAX(openApplicationTime) AS t "
            "FROM user_application_relation GROUP BY userId"
        ):
            u = by_id.setdefault(r["uid"], UserInfo(user_id=r["uid"]))
            u.project_count = r["n"]
            if r["t"]:
                u.last_active_ms = max(u.last_active_ms or 0, r["t"])
        con.close()
    except sqlite3.Error:
        pass

    # users that have logged in on this machine (storage.json tarsAgentGuideInfo)
    import json

    try:
        st = json.loads(env.storage_path.read_text(encoding="utf-8"))
        for uid in (st.get("tarsAgentGuideInfo") or {}).keys():
            by_id.setdefault(uid, UserInfo(user_id=uid)).logged_in_here = True
        for uid in by_id:
            by_id[uid].logged_in_here = uid in (st.get("tarsAgentGuideInfo") or {})
    except Exception:
        pass

    users = sorted(by_id.values(), key=lambda u: (u.is_current, u.logged_in_here, u.last_active_ms or 0), reverse=True)
    return users


def mark_current(env: ZFEnv, users: list[UserInfo]) -> None:
    """If the designer is running, query its RPC for the current account."""
    try:
        from .zf_rpc import current_user_account  # local import; optional dep on websocket-client
        acc = current_user_account(env)
    except Exception:
        return
    if not acc:
        return
    uid = acc.get("userId")
    uname = acc.get("userName") or ""
    for u in users:
        if u.user_id == uid:
            u.is_current = True
            # RPC userName is live and authoritative; prefer it over a stale
            # creatorName, and it backstops accounts whose DB name is empty.
            if uname:
                u.name = uname


def designer_running() -> bool:
    """Best-effort check that the Z-Factory designer process is running."""
    try:
        out = subprocess.check_output(
            ["tasklist", "/FO", "CSV", "/NH"], stderr=subprocess.DEVNULL, text=True
        )
    except Exception:
        return False
    for line in out.splitlines():
        low = line.lower()
        if "实在设计器" in line or "z-factory" in low or "zfactory" in low:
            return True
    return False
