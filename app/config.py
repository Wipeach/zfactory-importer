"""Locate Z-Factory data and the importer's own data dir."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def default_zf_data_dir() -> Path:
    appdata = os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))
    return Path(appdata) / "Z-Factory"


def importer_data_dir() -> Path:
    """The tool's own state: ledger, DB backups. Lives next to Z-Factory."""
    base = os.environ.get("ZFI_DATA_DIR")
    if base:
        return Path(base)
    return default_zf_data_dir() / "zfactory-importer"


@dataclass(frozen=True)
class ZFEnv:
    data_dir: Path

    @property
    def sqlite_path(self) -> Path:
        return self.data_dir / "sqlite.db"

    @property
    def run_config_path(self) -> Path:
        return self.data_dir / "run.config.json"

    @property
    def storage_path(self) -> Path:
        return self.data_dir / "storage.json"

    @property
    def applications_dir(self) -> Path:
        return self.data_dir / "applications"

    @property
    def backups_dir(self) -> Path:
        return importer_data_dir() / "backups"

    @property
    def ledger_path(self) -> Path:
        return importer_data_dir() / "ledger.json"

    def exists(self) -> bool:
        return self.sqlite_path.exists()


def load_env() -> ZFEnv:
    override = os.environ.get("ZFG_DATA_DIR")
    return ZFEnv(data_dir=Path(override) if override else default_zf_data_dir())
