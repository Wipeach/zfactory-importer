"""Shared fixtures: a fake Z-Factory data dir in tmp, with real table schema."""
from __future__ import annotations

import json
import os
import sqlite3
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

SCHEMA = """
CREATE TABLE application (
    applicationId TEXT, applicationType TEXT, encrypted INTEGER,
    createTime INTEGER, creatorId TEXT, creatorName TEXT
);
CREATE TABLE application_package (
    packageId TEXT, applicationId TEXT, applicationVersion TEXT,
    applicationName TEXT, factoryVersion TEXT, icon TEXT, description TEXT,
    packageLocalFullPath TEXT, lastUpdateTime INTEGER, lastUpdateBy TEXT,
    runtimeVersion TEXT, feature TEXT, examId TEXT
);
CREATE TABLE user_application_relation (
    userId TEXT, applicationId TEXT, applicationPackageId TEXT, collection TEXT,
    authorities TEXT, lastUploadTime INTEGER, lastDownloadTime INTEGER,
    cloudApplicationInfo TEXT, cloudPublishChannelList TEXT,
    cloudPublishRecordList TEXT, isCollection TEXT, collectionTime INTEGER,
    openApplicationTime INTEGER
);
"""


@pytest.fixture
def zenv(tmp_path, monkeypatch):
    """Build a fake Z-Factory env with schema + a sample project folder."""
    data_dir = tmp_path / "ZF"
    (data_dir / "applications").mkdir(parents=True)
    (data_dir / "run.config.json").write_text(
        json.dumps({"nodePortInfo": {"nodeBizPort": 23408}}), encoding="utf-8"
    )
    (data_dir / "storage.json").write_text(
        json.dumps({"tarsAgentGuideInfo": {"100001": True}}), encoding="utf-8"
    )
    db = data_dir / "sqlite.db"
    con = sqlite3.connect(db)
    con.executescript(SCHEMA)
    con.commit()
    con.close()

    # tool data dir in tmp too (backups + ledger)
    tool_dir = tmp_path / "zfi"
    monkeypatch.setenv("ZFI_DATA_DIR", str(tool_dir))

    from app.config import ZFEnv

    env = ZFEnv(data_dir=data_dir)
    return env


def make_project(parent: Path, name="DemoFlow", aid="AID1", with_main=True):
    root = parent / "src_proj"
    root.mkdir()
    meta = {
        "id": aid,
        "packageName": name,
        "version": "0.0.1",
        "factoryVersion": "7.1.0",
        "runtimeVersion": "7.3.6.0",
        "supportVersion": "7.3.6",
        "supportPatch": "0",
        "lastSaveVersion": "7.3.6.0",
    }
    (root / "szrpa.json").write_text(json.dumps(meta), encoding="utf-8")
    (root / "project.flow").write_text("{}", encoding="utf-8")
    if with_main:
        (root / "main.sz").write_text("dummy", encoding="utf-8")
    return root


def zip_project(tmp_path: Path, root: Path, zip_path: Path) -> Path:
    with zipfile.ZipFile(zip_path, "w") as zf:
        for p in root.rglob("*"):
            zf.write(p, p.relative_to(root.parent))
    return zip_path
