"""spec/vectors/update.vec.json 的可执行版本：契约写什么，这里就跑什么。"""
import json
import os
import io
import tarfile

import pytest

from stlx import updater as U
from stlx.host import Host


class _Http:
    def __init__(self, payload):
        self.payload = payload

    def get_json(self, url, headers=None, timeout=8):
        return {}

    def download(self, url, dest, max_bytes=0, timeout=60):
        with open(dest, "wb") as f:
            f.write(self.payload)
        return len(self.payload)


def _pkg(tmp_path):
    p = tmp_path / "pkg.tar.gz"
    with tarfile.open(str(p), "w:gz") as tf:
        ti = tarfile.TarInfo("stlx/a.txt")
        ti.size = 1
        tf.addfile(ti, io.BytesIO(b"a"))
    return p


def _host(tmp_path, http):
    h = Host(str(tmp_path / "cfg"))
    h.http = http
    return h


def test_update_vectors(tmp_path, spec_dir):
    if spec_dir is None:
        pytest.skip("spec 目录不在")
    cases = json.load(open(os.path.join(spec_dir, "vectors", "update.vec.json")))["cases"]
    for c in cases:
        work = tmp_path / c["name"]
        pkg = _pkg(tmp_path)
        data = pkg.read_bytes()
        rel = dict(c["release"])
        if rel.get("sha256") == "@pkg":
            rel["sha256"] = U.sha256_file(str(pkg))
        elif "sha256" not in rel:
            rel.pop("sha256", None)
        up = U.Updater(_host(work, _Http(data)), "o/r", "stlx-linux-x86_64.tar.gz", "0.1.0")
        if c["expect"] == "reject":
            with pytest.raises(U.UpdateError):
                up.apply(rel, str(work))
            assert not (work / "versions").exists(), c["name"]
            assert not (work / "current.txt").exists(), c["name"]
        else:
            up.apply(rel, str(work))
            assert open(os.path.join(str(work), "current.txt")).read() == rel["version"], c["name"]
