import io
import os
import tarfile

import pytest

from stlx import updater as U
from stlx.host import Host


def test_semver():
    assert U.ver_tuple("v0.1.2") == (0, 1, 2)
    assert U.ver_tuple("1.0") == (1, 0, 0)
    assert U.is_newer("0.1.1", "0.1.0")
    assert not U.is_newer("0.1.0", "0.1.0")
    assert not U.is_newer("0.0.9", "0.1.0")


def _tar(path, files):
    with tarfile.open(path, "w:gz") as tf:
        for name, data in files.items():
            b = data.encode()
            info = tarfile.TarInfo(name)
            info.size = len(b)
            tf.addfile(info, io.BytesIO(b))


def test_extract_rejects_traversal(tmp_path):
    p = tmp_path / "bad.tar.gz"
    _tar(str(p), {"../evil.txt": "x"})
    with pytest.raises(U.UpdateError):
        U._safe_extract(str(p), str(tmp_path / "out"))


def test_extract_rejects_symlink(tmp_path):
    p = tmp_path / "link.tar.gz"
    with tarfile.open(str(p), "w:gz") as tf:
        info = tarfile.TarInfo("a/b")
        info.type = tarfile.SYMTYPE
        info.linkname = "/etc/passwd"
        tf.addfile(info)
    with pytest.raises(U.UpdateError):
        U._safe_extract(str(p), str(tmp_path / "out"))


def test_extract_ok(tmp_path):
    p = tmp_path / "ok.tar.gz"
    _tar(str(p), {"stlx/x.txt": "hello"})
    dest = tmp_path / "out"
    U._safe_extract(str(p), str(dest))
    assert (dest / "stlx" / "x.txt").read_text() == "hello"


class FakeHttp:
    def __init__(self, payload=b"pkg", release=None):
        self.payload = payload
        self.release = release or {}
        self.downloaded = 0

    def get_json(self, url, headers=None, timeout=8):
        return self.release

    def download(self, url, dest, max_bytes=0, timeout=60):
        with open(dest, "wb") as f:
            f.write(self.payload)
        self.downloaded += 1
        return len(self.payload)


def _host(tmp_path, http):
    h = Host(config_dir=str(tmp_path / "cfg"))
    h.http = http
    return h


def test_check_returns_asset(tmp_path):
    rel = {"tag_name": "v0.2.0", "body": "sha256: abc", "assets": [
        {"name": "stlx-linux-x86_64.tar.gz", "browser_download_url": "https://github.com/x",
         "size": 3}]}
    h = _host(tmp_path, FakeHttp(release=rel))
    up = U.Updater(h, "o/r", "stlx-linux-x86_64.tar.gz", "0.1.0")
    got = up.check()
    assert got["version"] == "0.2.0" and got["sha256"] == "abc"


def test_check_ignores_same_version(tmp_path):
    rel = {"tag_name": "v0.1.0", "assets": []}
    h = _host(tmp_path, FakeHttp(release=rel))
    up = U.Updater(h, "o/r", "x.tar.gz", "0.1.0")
    assert up.check() is None


def test_apply_and_rollback(tmp_path, monkeypatch):
    pkg = tmp_path / "pkg.tar.gz"
    _tar(str(pkg), {"stlx/new.txt": "new"})
    data = pkg.read_bytes()
    digest = U.sha256_file(str(pkg))
    rel = {"tag_name": "v0.2.0", "body": "sha256: " + digest, "assets": [
        {"name": "stlx-linux-x86_64.tar.gz", "browser_download_url": "https://github.com/x",
         "size": len(data)}]}
    h = _host(tmp_path, FakeHttp(payload=data, release=rel))
    up = U.Updater(h, "o/r", "stlx-linux-x86_64.tar.gz", "0.1.0")
    got = up.check()
    work = str(tmp_path / "work")
    path = up.apply(got, work)
    assert os.path.isfile(os.path.join(path, "stlx", "new.txt"))
    assert open(os.path.join(work, "current.txt")).read() == "0.2.0"
    # 装第二版，然后回滚
    rel2 = dict(rel, tag_name="v0.3.0")
    rel2["assets"] = [dict(rel["assets"][0])]
    h.http = FakeHttp(payload=data, release=rel2)
    up2 = U.Updater(h, "o/r", "stlx-linux-x86_64.tar.gz", "0.1.0")
    up2.apply(up2.check(), work)
    assert open(os.path.join(work, "current.txt")).read() == "0.3.0"
    back = up2.rollback(work)
    assert back.endswith("0.2.0")
    assert open(os.path.join(work, "current.txt")).read() == "0.2.0"


def test_apply_rejects_bad_sha(tmp_path):
    pkg = tmp_path / "pkg.tar.gz"
    _tar(str(pkg), {"stlx/a.txt": "a"})
    data = pkg.read_bytes()
    rel = {"version": "0.2.0", "url": "https://github.com/x", "sha256": "deadbeef",
           "size": len(data)}
    h = _host(tmp_path, FakeHttp(payload=data))
    up = U.Updater(h, "o/r", "stlx-linux-x86_64.tar.gz", "0.1.0")
    with pytest.raises(U.UpdateError):
        up.apply(rel, str(tmp_path / "work"))


def test_skip_window(tmp_path):
    h = _host(tmp_path, FakeHttp())
    up = U.Updater(h, "o/r", "x", "0.1.0")
    assert not up.skipped("0.2.0")
    up.skip("0.2.0")
    assert up.skipped("0.2.0")
    assert not up.skipped("0.3.0")


def test_download_rejects_non_github(tmp_path):
    from stlx.host import Http, PluginError
    with pytest.raises(PluginError):
        Http().download("http://evil.example.com/a.zip", str(tmp_path / "x"))  # allow-check
