"""Append-only import ledger — the backbone of rollback.

Every successful import writes one entry describing exactly what was created,
so rollback can reverse it deterministically: delete the folder we own, delete
only this user's relation row, and delete the global rows if nobody else uses
them. A full sqlite backup is also referenced for nuclear restore.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Optional


def _atomic_write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []


def list_entries(ledger_path: Path) -> list[dict]:
    entries = _load(ledger_path)
    entries.sort(key=lambda e: e.get("timestamp", 0), reverse=True)
    return entries


def get_entry(ledger_path: Path, import_id: str) -> Optional[dict]:
    for e in _load(ledger_path):
        if e.get("import_id") == import_id:
            return e
    return None


def add_entry(ledger_path: Path, entry: dict) -> dict:
    entries = _load(ledger_path)
    entries.append(entry)
    _atomic_write(ledger_path, entries)
    return entry


def update_entry(ledger_path: Path, import_id: str, patch: dict) -> Optional[dict]:
    entries = _load(ledger_path)
    for e in entries:
        if e.get("import_id") == import_id:
            e.update(patch)
            _atomic_write(ledger_path, entries)
            return e
    return None


def new_entry(**fields) -> dict:
    """Build a ledger entry with required bookkeeping fields."""
    now_ms = int(datetime.now().timestamp() * 1000)
    entry = {
        "import_id": fields.get("import_id"),
        "timestamp": now_ms,
        "human_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "status": "active",
    }
    entry.update(fields)
    entry.pop("import_id", None)
    entry["import_id"] = fields.get("import_id")
    return entry
