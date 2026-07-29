"""Inspect a source folder / zip / .sz and extract what the importer needs."""
from __future__ import annotations

import json
import shutil
import tempfile
import uuid
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .config import importer_data_dir

VERSION_FIELDS = (
    "version",
    "factoryVersion",
    "runtimeVersion",
    "supportVersion",
    "supportPatch",
    "lastSaveVersion",
)


@dataclass
class Inspection:
    ok: bool = False
    kind: str = "invalid"  # folder | zip | sz_encrypted | invalid
    source: str = ""
    root: Optional[str] = None  # absolute folder that contains szrpa.json
    package_name: str = ""
    application_id: str = ""
    versions: dict = field(default_factory=dict)
    has_main_sz: bool = False
    has_szrpa: bool = False
    has_project_flow: bool = False
    component_versions: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "kind": self.kind,
            "source": self.source,
            "root": self.root,
            "package_name": self.package_name,
            "application_id": self.application_id,
            "versions": self.versions,
            "has_main_sz": self.has_main_sz,
            "has_szrpa": self.has_szrpa,
            "has_project_flow": self.has_project_flow,
            "component_versions": self.component_versions,
            "warnings": self.warnings,
            "error": self.error,
        }


def _find_szrpa_root(base: Path) -> Optional[Path]:
    """Locate the folder containing szrpa.json (root or one level deep)."""
    if (base / "szrpa.json").exists():
        return base
    for child in base.iterdir():
        if child.is_dir() and (child / "szrpa.json").exists():
            return child
    return None


def _scan_components(root: Path) -> dict:
    by_ver: dict[str, set] = defaultdict(set)
    for task in root.glob("*.task"):
        try:
            data = json.loads(task.read_text(encoding="utf-8"))
        except Exception:
            continue
        for ent in (data.get("componentModelEntities") or {}).values():
            if ent.get("id") == "MAIN_COMPONENT":
                continue
            t = ent.get("type") or "?"
            v = str(ent.get("version") or "None")
            by_ver[v].add(t)
    return {v: sorted(s) for v, s in by_ver.items()}


def inspect_source(source: str) -> Inspection:
    src = Path(source).expanduser()
    if not src.exists():
        return Inspection(kind="invalid", source=source, error="路径不存在")

    # --- standalone encrypted .sz export: not importable this way ---
    if src.is_file() and src.suffix.lower() == ".sz":
        return Inspection(
            kind="sz_encrypted",
            source=source,
            error=(
                "这是加密的 .sz 流程包,无法用改库方式导入(社区版导入按钮被禁的就是它)。"
                "请提供解压后的源文件夹或其 zip 压缩包。"
            ),
        )

    # --- zip: extract into a managed work dir ---
    if src.is_file() and src.suffix.lower() == ".zip":
        work = importer_data_dir() / "work" / uuid.uuid4().hex
        work.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(src) as zf:
                # tolerate GBK chinese filenames
                for info in zf.infolist():
                    try:
                        name = info.filename.encode("cp437").decode("gbk")
                    except Exception:
                        name = info.filename
                    target = (work / name).resolve()
                    if not str(target).startswith(str(work.resolve())):
                        continue  # zip-slip guard
                    if info.is_dir():
                        target.mkdir(parents=True, exist_ok=True)
                    else:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with zf.open(info) as src_f, open(target, "wb") as dst_f:
                            shutil.copyfileobj(src_f, dst_f)
        except zipfile.BadZipFile as exc:
            return Inspection(kind="invalid", source=source, error=f"zip 损坏: {exc}")
        root = _find_szrpa_root(work)
        if root is None:
            return Inspection(kind="zip", source=source, root=None,
                              error="zip 内未找到 szrpa.json,可能不是 RPA 工程包")
        return _finalize(src, root, kind="zip")

    # --- folder ---
    if src.is_dir():
        root = _find_szrpa_root(src)
        if root is None:
            return Inspection(kind="invalid", source=source,
                              error="文件夹内未找到 szrpa.json")
        return _finalize(src, root, kind="folder")

    return Inspection(kind="invalid", source=source, error="不支持的源类型")


def _finalize(src: Path, root: Path, kind: str) -> Inspection:
    res = Inspection(ok=True, kind=kind, source=str(src), root=str(root))
    res.has_szrpa = (root / "szrpa.json").exists()
    res.has_main_sz = (root / "main.sz").exists()
    res.has_project_flow = (root / "project.flow").exists()

    meta = {}
    if res.has_szrpa:
        try:
            meta = json.loads((root / "szrpa.json").read_text(encoding="utf-8"))
        except Exception:
            res.warnings.append("szrpa.json 解析失败")
    res.package_name = meta.get("packageName", "")
    res.application_id = str(meta.get("id", "") or "")
    res.versions = {k: meta.get(k, "") for k in VERSION_FIELDS}
    res.component_versions = _scan_components(root)

    if not res.has_main_sz:
        res.warnings.append("缺少 main.sz:导入后可能无法运行(externalRun 依赖 main.sz)")
    if not res.has_project_flow:
        res.warnings.append("缺少 project.flow")
    if not res.application_id:
        res.warnings.append("szrpa.json 缺少 id")
    return res
