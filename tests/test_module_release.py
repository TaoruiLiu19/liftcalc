"""Release selection, rollback and failure isolation on a disposable host."""
import hashlib
import json
import zipfile

import pytest

from integration import module
from integration.active import resolve


def archive(tmp_path, data, corrupt=False, api=1):
    path = tmp_path / (data + ".zip")
    manifest = {
        "module": "liftcalc",
        "versions": {"api": api, "project": 1},
        "files": {"engine/test.py": hashlib.sha256(data.encode()).hexdigest()},
    }
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("engine/test.py", "bad" if corrupt else data)
        z.writestr("manifest.json", json.dumps(manifest))
    return path


@pytest.fixture
def host(tmp_path, monkeypatch):
    target = tmp_path / "test host"
    target.mkdir()
    (target / "existing.txt").write_text("preserve", "utf8")
    # Real isolated Python and Edge probes run on every build and sync.
    monkeypatch.setattr(module, "verify", lambda folder, python: module.verify_files(folder))
    return target


def test_update_is_idempotent_and_reversible(tmp_path, host):
    a = module.switch(host, archive(tmp_path, "one"))
    with pytest.raises(ValueError, match="没有可用"):
        module.switch(host)
    b = module.switch(host, archive(tmp_path, "two"))
    assert a != b
    assert module.switch(host, tmp_path / "two.zip") == resolve(host) == b
    assert resolve(host, previous=True) == a
    assert module.switch(host) == resolve(host) == a
    assert (host / "existing.txt").read_text("utf8") == "preserve"


def test_failures_keep_both_versions(tmp_path, host, monkeypatch):
    a = module.switch(host, archive(tmp_path, "one"))
    b = module.switch(host, archive(tmp_path, "two"))
    with pytest.raises(ValueError, match="校验"):
        module.switch(host, archive(tmp_path, "badfile", corrupt=True))
    with pytest.raises(ValueError, match="不兼容"):
        module.switch(host, archive(tmp_path, "api", api=2))
    with module.exclusive(host / "modules/liftcalc"), pytest.raises(FileExistsError):
        module.switch(host, tmp_path / "one.zip")

    def fail(folder, python):
        raise RuntimeError("probe failed")

    monkeypatch.setattr(module, "verify", fail)
    with pytest.raises(RuntimeError, match="probe"):
        module.switch(host, archive(tmp_path, "three"))
    assert resolve(host) == b
    assert resolve(host, previous=True) == a
    assert set(a.parent.iterdir()) == {a, b}


def test_recheck_rollback_files(tmp_path, host):
    a = module.switch(host, archive(tmp_path, "one"))
    b = module.switch(host, archive(tmp_path, "two"))
    (a / "engine/test.py").write_text("bad", "utf8")
    with pytest.raises(ValueError, match="校验"):
        module.switch(host)
    assert resolve(host) == b


@pytest.mark.parametrize("bad", ["../out", "/out", "C:/out", "a\\b", "a:stream", "aux", "a.", "FILE"])
def test_windows_zip_paths(tmp_path, bad):
    stage = tmp_path / "stage"
    stage.mkdir()
    path = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("file", "first")
        z.writestr(bad.replace("\\", "/"), "second")
    if "\\" in bad:
        # ZipFile.writestr normalizes backslashes on Windows.
        path.write_bytes(path.read_bytes().replace(b"a/b", b"a\\b"))
    with pytest.raises(ValueError, match="非法"):
        module.unpack(path, stage)
    assert not (tmp_path / "out").exists()
