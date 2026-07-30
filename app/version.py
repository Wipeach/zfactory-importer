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


def _parse_install_version(run_config: Path) -> tuple[str, str, str, str]:
    """Parse the full version from the install path the running designer wrote
    into run.config.json.

    Returns (full, factory3, patch, install_path). The install path is
    overwritten by whichever version launched last, so on a machine with
    several Z-Factory installs it identifies the *current* one.
    """
    try:
        rc = json.loads(run_config.read_text(encoding="utf-8"))
    except Exception:
        return "", "", "", ""
    install = rc.get("appInstallPath") or rc.get("nodePath") or ""
    for seg in re.findall(r"[A-Za-z0-9_.()+\-]+", str(install)):
        if not _VER_RE.match(seg):
            continue
        parts = seg.split(".")
        factory = ".".join(parts[:3])
        patch = parts[3] if len(parts) == 4 else "0"
        full = ".".join(parts[:4]) if len(parts) == 4 else factory
        return full, factory, patch, str(install)
    return "", "", "", str(install)


def detect_current_version(env) -> dict:
    """Build the version field set that matches the installed designer.

    Authority order: the install path in run.config.json (written by the
    currently running version, carries the full 4-part number) wins; the
    storage.json productVersion is used as a fallback and cross-check. This
    matters when several Z-Factory versions share one data directory.
    """
    storage_factory = _storage_product_version(env.storage_path)
    full, inst_factory, patch, install_path = _parse_install_version(
        env.run_config_path
    )

    if full:
        factory = inst_factory
        runtime = full
        source = f"当前安装路径:{install_path}"
    elif storage_factory:
        factory = storage_factory
        patch = "0"
        runtime = factory
        source = "storage.json productVersion"
    else:
        return {
            "factoryVersion": "",
            "supportVersion": "",
            "runtimeVersion": "",
            "lastSaveVersion": "",
            "supportPatch": "",
            "detected": False,
            "source": "",
            "install_path": install_path,
            "warning": "",
        }

    warning = ""
    if storage_factory and inst_factory and storage_factory != inst_factory:
        warning = (
            f"数据目录记录的版本({storage_factory})与当前安装路径版本"
            f"({inst_factory})不一致,已采用当前安装路径的 {runtime}。"
            "若不是你想要的版本,请启动对应版本的设计器后再刷新。"
        )

    return {
        "factoryVersion": factory,
        "supportVersion": factory,
        "runtimeVersion": runtime,
        "lastSaveVersion": runtime,
        "supportPatch": patch,
        "detected": True,
        "source": source,
        "install_path": install_path,
        "warning": warning,
    }

