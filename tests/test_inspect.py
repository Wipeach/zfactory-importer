from app.inspect import inspect_source
from .conftest import make_project, zip_project


def test_inspect_folder_ok(tmp_path):
    root = make_project(tmp_path)
    r = inspect_source(str(root))
    assert r.ok and r.kind == "folder"
    assert r.has_main_sz is True
    assert r.application_id == "AID1"
    assert r.package_name == "DemoFlow"
    assert r.versions["runtimeVersion"] == "7.3.6.0"


def test_inspect_missing_main_sz_warns(tmp_path):
    root = make_project(tmp_path, with_main=False)
    r = inspect_source(str(root))
    assert r.ok
    assert any("main.sz" in w for w in r.warnings)


def test_inspect_zip_ok(tmp_path):
    root = make_project(tmp_path)
    zp = tmp_path / "pack.zip"
    zip_project(tmp_path, root, zp)
    r = inspect_source(str(zp))
    assert r.ok and r.kind == "zip"
    assert r.application_id == "AID1"


def test_inspect_sz_encrypted_rejected(tmp_path):
    f = tmp_path / "flow.sz"
    f.write_text("encrypted garbage", encoding="utf-8")
    r = inspect_source(str(f))
    assert r.ok is False
    assert r.kind == "sz_encrypted"


def test_inspect_invalid_path(tmp_path):
    r = inspect_source(str(tmp_path / "nope"))
    assert r.ok is False
    assert r.kind == "invalid"
