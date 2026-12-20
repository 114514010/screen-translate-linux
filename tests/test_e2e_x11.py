import json
import os
import subprocess
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


@pytest.fixture(scope="session")
def display():
    """优先自起一台干净 Xvfb，避免和别人屏幕上的窗口互相干扰。"""
    if os.environ.get("STLX_E2E_REUSE_DISPLAY") and os.environ.get("DISPLAY"):
        yield os.environ["DISPLAY"]
        return
    from shutil import which
    if which("Xvfb") is None:
        pytest.skip("没有 Xvfb，也没有可复用的 DISPLAY")
    num = 97
    proc = subprocess.Popen(["Xvfb", ":%d" % num, "-screen", "0", "1280x800x24"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    if proc.poll() is not None:
        pytest.skip("Xvfb 起不来")
    old = os.environ.get("DISPLAY")
    os.environ["DISPLAY"] = ":%d" % num
    yield os.environ["DISPLAY"]
    if old is None:
        os.environ.pop("DISPLAY", None)
    else:
        os.environ["DISPLAY"] = old
    proc.terminate()


@pytest.fixture(scope="session")
def tkpy():
    from stlx.tkcheck import find_tk_python
    p = find_tk_python()
    if not p:
        pytest.skip("没有能开窗的 Python（Tk 崩）")
    return p


def _shot(path, disp):
    subprocess.run(["import", "-window", "root", path], check=True, timeout=15,
                   env=dict(os.environ, DISPLAY=disp))
    return path


def _ocr(path, lang):
    from PIL import Image
    from stlx.ocr import TesseractOcr
    return TesseractOcr(lang=lang, min_conf=30).ocr(Image.open(path))


def test_capture_and_ocr_real_screen(display, tkpy, tmp_path):
    win = subprocess.Popen([tkpy, os.path.join(HERE, "_show_text.py"),
                            "Attention mechanism is the key idea", "20000"],
                           cwd=ROOT, env=dict(os.environ, DISPLAY=display))
    try:
        time.sleep(2.5)
        shot = _shot(str(tmp_path / "s1.png"), display)
        lines = _ocr(shot, "eng")
        joined = " ".join(ln["text"] for ln in lines).lower()
        assert "attention" in joined and "mechanism" in joined, joined[:200]
    finally:
        win.terminate()


def test_overlay_draws_chinese(display, tkpy, tmp_path):
    script = (
        "import sys;sys.path.insert(0,%r);"
        "from stlx.overlay import Overlay;"
        "o=Overlay(size=(1280,800),auto_quit_ms=8000);"
        "o.show([{'box':(60,60,320,48),'text':'注意力机制是核心'}]);"
        "o.run()" % ROOT
    )
    p = subprocess.Popen([tkpy, "-c", script], cwd=ROOT,
                         env=dict(os.environ, DISPLAY=display))
    try:
        time.sleep(2.5)
        joined = "".join(ln["text"] for ln in
                         _ocr(_shot(str(tmp_path / "s2.png"), display), "chi_sim")).replace(" ", "")
        assert "注意力" in joined, "覆盖层没画出中文，识别到：%r" % joined
    finally:
        p.terminate()


def test_full_app_shows_translation(display, tkpy, tmp_path):
    """真实程序：截屏→识别→翻译→贴字；检查屏幕上出现中文且进程不崩。"""
    win = subprocess.Popen([tkpy, os.path.join(HERE, "_show_text.py"),
                            "Attention mechanism is the key idea", "40000"],
                           cwd=ROOT, env=dict(os.environ, DISPLAY=display))
    env = dict(os.environ, DISPLAY=display, STLX_WORKDIR=str(tmp_path / "work"),
               STLX_NO_UPDATE="1", HOME=os.path.expanduser("~"))
    app = subprocess.Popen([tkpy, "-m", "stlx", "run", "--interval", "0.8",
                            "--hotkey", "stdin", "--max-lines", "2"],
                           cwd=ROOT, env=env, stdin=subprocess.PIPE,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        found, log = "", ""
        deadline = time.time() + 120
        while time.time() < deadline:
            time.sleep(4.0)
            joined = "".join(ln["text"] for ln in
                             _ocr(_shot(str(tmp_path / "s3.png"), display), "chi_sim")).replace(" ", "")
            cjk = [c for c in joined if "\u4e00" <= c <= "\u9fff"]
            if len(cjk) >= 3:
                found = joined
                break
            if app.poll() is not None:
                log = app.stdout.read() or ""
                break
        if app.poll() is not None:
            pytest.fail("程序退出（code=%s）：\n%s" % (app.returncode, log[:800]))
        assert found, "屏幕上看不到中文译文"
    finally:
        app.terminate()
        win.terminate()
