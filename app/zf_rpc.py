"""Minimal loopback RPC to detect the currently logged-in user (optional).

Only used to highlight the active account in the UI. The importer itself never
needs this; if the designer is off, detection simply returns None.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Optional


def _read_port(run_config: Path) -> Optional[int]:
    if not run_config.exists():
        return None
    try:
        data = json.loads(run_config.read_text(encoding="utf-8"))
    except Exception:
        return None
    node = data.get("nodePortInfo") or {}
    return data.get("nodeBizPort") or node.get("nodeBizPort")


def current_login_status(env) -> dict:
    """Cheap, read-only check of whether current-login detection can work.

    Does NOT open a connection (that is left to current_user_id). Used so the
    UI can explain why no account is highlighted, instead of failing silently.
    """
    try:
        import websocket  # type: ignore  # noqa: F401
    except Exception:
        return {
            "available": False,
            "reason": "未安装 websocket-client(重启 start.bat 会自动安装)",
        }
    port = _read_port(env.run_config_path)
    if not port:
        return {
            "available": False,
            "reason": "未读到设计器 RPC 端口(设计器可能未启动)",
        }
    return {"available": True, "reason": ""}


def current_user_id(env) -> Optional[str]:
    port = _read_port(env.run_config_path)
    if not port:
        return None
    try:
        import websocket  # type: ignore
    except Exception:
        return None

    client_id = f"importer-{uuid.uuid4().hex}"
    url = f"ws://127.0.0.1:{port}/?clientId={client_id}"
    try:
        ws = websocket.create_connection(url, timeout=3, suppress_origin=True)
    except Exception:
        return None

    call_id = f"importer-{uuid.uuid4().hex}"
    try:
        ws.send(json.dumps({
            "packetType": "methodCall",
            "body": {
                "callId": call_id,
                "serviceName": "LoginService",
                "methodName": "getCurrentUserAccount",
                "args": [],
            },
        }))
        # wait briefly for the matching result
        import time
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            ws.settimeout(max(0.5, deadline - time.monotonic()))
            raw = ws.recv()
            if not raw:
                break
            frame = json.loads(raw)
            if frame.get("messageType") == "connectionConfirm":
                continue
            body = frame.get("body") or {}
            if frame.get("packetType") == "callResult" and body.get("callId") == call_id:
                result = body.get("result") or {}
                data = result.get("data", result) if isinstance(result, dict) else {}
                return str(data.get("userId")) if data.get("userId") else None
        return None
    except Exception:
        return None
    finally:
        try:
            ws.close()
        except Exception:
            pass
