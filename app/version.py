"""Detect the locally installed Z-Factory version, to auto-fit a project."""
from __future__ import annotations

import json
import re
from pathlib import Path

_VER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:\.(\d+))?$")


def _storage_product_version(storage: Path) -> str:
    try:
        st = json.loads(storage.read_text(encoding="utf-8"))
    except Exception:
        return ""
    pv = st.get("productVersion") or ""
    return str(pv)


def _install_patch(run_config: Path, factory: str) -> str:
    """Return the runtime patch (4th part) if the install path matches factory."""
    try:
        rc = json.loads(run_config.read_text(encoding="utf-8"))
    except Exception:
        return "0"
    install = rc.get("appInstallPath") or rc.get("nodePath") or ""
    for seg in re.findall(r"[A-Za-z0-9_.()+\-]+", str(install)):
        m = _VER_RE.match(seg)
        if not m:
            continue
        parts = seg.split(".")
        base3 = ".".join(parts[:3])
        if base3 == factory and len(parts) == 4:
            return parts[3]
        if not factory:
            return parts[3] if len(parts) == 4 else "0"
    return "0"


def detect_current_version(env) -> dict:
    """Build the version field set that matches the installed designer."""
    factory = _storage_product_version(env.storage_path)
    patch = _install_patch(env.run_config_path, factory)
    # if we only learned the version from the install path, recover factory
    if not factory:
        try:
            rc = json.loads(env.run_config_path.read_text(encoding="utf-8"))
            install = rc.get("appInstallPath") or ""
            for seg in re.findall(r"[A-Za-z0-9_.()+\-]+", install):
                m = _VER_RE.match(seg)
                if m:
                    parts = seg.split(".")
                    factory = ".".join(parts[:3])
                    patch = parts[3] if len(parts) == 4 else "0"
                    break
        except Exception:
            pass

    runtime_full = (factory + "." + patch) if factory else ""
    return {
        "factoryVersion": factory,
        "supportVersion": factory,
        "runtimeVersion": runtime_full,
        "lastSaveVersion": runtime_full,
        "supportPatch": patch,
        "detected": bool(factory),
    }
