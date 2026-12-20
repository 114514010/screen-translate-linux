"""命令行入口：run / serve / update / rollback / terms / doctor。"""

import argparse
import os
import select
import sys
import threading
import time

from . import HOST_API, __version__
from .host import Host, PluginError
from .updater import UpdateError, Updater, sha256_file

REPO = "114514010/screen-translate-linux"
ASSET = "stlx-linux-x86_64.tar.gz"
DATA_DIR = os.path.expanduser("~/.local/share/stlx")


def workdir():
    return os.environ.get("STLX_WORKDIR") or DATA_DIR


def make_host():
    h = Host()
    n = h.load_external()
    if n:
        h.audit.log("plugins_external", ok=True, note=str(n))
    return h


def _ask(prompt, timeout=15):
    """带超时的 y/n/s 询问；非交互环境直接返回 None（不阻塞服务）。"""
    sys.stdout.write(prompt)
    sys.stdout.flush()
    if not sys.stdin.isatty():
        sys.stdout.write("\n")
        return None
    try:
        r, _, _ = select.select([sys.stdin], [], [], timeout)
    except (OSError, ValueError):
        return None
    if not r:
        sys.stdout.write("\n（超时，跳过）\n")
        return None
    return (sys.stdin.readline() or "").strip().lower()


def maybe_update(host, yes=False, quiet=False):
    """启动前问 GitHub 有没有新版；有就下载、校验、切换，告知用户。"""
    if os.environ.get("STLX_NO_UPDATE") in ("1", "true", "yes"):
        return None
    up = Updater(host, REPO, ASSET, __version__)
    try:
        rel = up.check(allow_cached=True)
    except Exception as e:
        if not quiet:
            print("（更新检查失败，跳过：%s）" % str(e)[:80])
        return None
    if not rel:
        return None
    if up.skipped(rel["version"]):
        return None
    print("发现新版本 %s（当前 %s）" % (rel["version"], __version__))
    if rel.get("notes"):
        print("更新说明：%s" % rel["notes"].splitlines()[0][:120])
    ans = "y" if yes else _ask("是否现在更新？[y] 更新 / [n] 跳过 / [s] 7 天内不再问: ")
    if ans in ("s", "skip"):
        up.skip(rel["version"])
        print("已记录：7 天内不再提示该版本。")
        return None
    if ans != "y":
        print("已跳过，继续使用 %s。" % __version__)
        return None
    try:
        path = up.apply(rel, workdir())
    except (UpdateError, PluginError, OSError) as e:
        host.audit.log("update_fail", ok=False, note=str(e)[:100])
        print("更新失败：%s（已保持当前版本，可用 `stlx rollback` 回滚）" % e)
        return None
    print("已更新到 %s，装到 %s；重启程序生效。" % (rel["version"], path))
    return rel["version"]


def _ensure_tk():
    """当前解释器的 Tk 不可用时，换一个能用的解释器重跑（自己编的 Python 常见这毛病）。"""
    from .tkcheck import find_tk_python, tk_ok
    if tk_ok(sys.executable):
        return
    alt = find_tk_python()
    if alt and os.environ.get("STLX_REEXEC") != "1":
        print("当前 Python 的 Tk 开窗会崩，改用 %s 重跑。" % alt)
        env = dict(os.environ, STLX_REEXEC="1")
        os.execve(alt, [alt, "-m", "stlx"] + sys.argv[1:], env)
    if not alt:
        print("这台机器没有能开窗的 Python（Tk/Pillow 不可用），识屏界面上不去。")
        print("装一下：sudo apt install python3-tk python3-pil")
        sys.exit(2)


def _load_translate(host):
    from .plugins.translate import TranslatePlugin
    p = TranslatePlugin(user_terms=os.path.join(host.config_dir, "terms.txt"))
    host.register(p)
    p.start(host)
    return p


# ---------------- 识屏翻译 ----------------
def cmd_run(args):
    host = make_host()
    _ensure_tk()
    maybe_update(host, yes=args.yes)
    if not os.environ.get("DISPLAY"):
        print("没有 DISPLAY：这台机器没有桌面，识屏跑不了。")
        print("改用它当翻译服务：stlx serve")
        return 2
    tr = _load_translate(host)
    if tr.backend is None:
        print("提示：本机没有可用的机器翻译模型（argos en→zh 未安装），当前只会显示术语对照。")
        print("装模型：tools/install-mt.sh    或  serve 起来后 `stlx config server <url> <token>`")

    from .capture import X11Capture
    from .ocr import TesseractOcr
    from .overlay import Overlay
    from .pipeline import Pipeline

    cap = X11Capture()
    try:
        img = cap.grab()
        size = img.size
    except Exception as e:
        print("截屏失败：%s" % e)
        return 2
    ocr = TesseractOcr(lang=args.lang, min_conf=args.min_conf)
    if not ocr.available():
        print("tesseract 缺少语言包 %s：sudo apt install tesseract-ocr-eng" % args.lang)
        return 2
    overlay = Overlay(size=size, max_boxes=args.max_lines)
    pipe = Pipeline(cap, ocr, tr.translate, overlay,
                    interval=args.interval, max_lines=args.max_lines)

    running = threading.Event()
    running.set()

    def on_toggle():
        if running.is_set():
            running.clear()
            overlay.hide()
            overlay.note("已暂停 · Ctrl+G / F8 恢复")
        else:
            running.set()
            overlay.note("识屏翻译中")

    def worker():
        while running.wait():
            if not running.is_set():
                continue
            try:
                pipe.step()
            except Exception as e:
                host.audit.log("run_fail", ok=False, note=str(e)[:100])
                overlay.note("出错了：%s" % str(e)[:40])
                time.sleep(1.0)
            time.sleep(args.interval)

    hk = args.hotkey
    if hk in ("auto", "evdev"):
        from .hotkey import EvdevHotkey, pick
        if hk == "evdev" and not EvdevHotkey.usable():
            print("evdev 不可用（需要 root 且存在 /dev/input/event*），回落到回车触发。")
            hk = "stdin"
        elif hk == "auto":
            hk = "evdev" if EvdevHotkey.usable() else "stdin"
    if hk == "auto":
        hk = "stdin"

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    if hk == "evdev":
        from .hotkey import EvdevHotkey
        EvdevHotkey(on_toggle, audit=host.audit).start()
        overlay.note("识屏翻译中 · Ctrl+G 或 F8 开/关")
    else:
        print("热键：回车 开/关，q 回车 退出（evdev 全局热键需要 root）")
        from .hotkey import StdInHotkey
        StdInHotkey(on_toggle, on_quit=lambda: (running.clear(), overlay.hide())).start()
        overlay.note("识屏翻译中 · 回车开/关")

    try:
        overlay.run()
    except KeyboardInterrupt:
        pass
    finally:
        running.clear()
        host.stop_all()
    return 0


# ---------------- 服务模式 ----------------
def cmd_serve(args):
    host = make_host()
    maybe_update(host, yes=args.yes)
    from .server import TranslateServer, ensure_token
    tr = _load_translate(host)
    if tr.backend is None:
        print("警告：本机没有机器翻译模型，服务只能返回术语对照。")
        print("装模型：tools/install-mt.sh")
    token = ensure_token(host.store)
    port = args.port
    srv = TranslateServer(tr.translate, token, host.audit, port=port, version=__version__)
    srv.start()
    print("监听 http://127.0.0.1:%d   token=%s" % (port, token))
    print("健康检查：curl -s http://127.0.0.1:%d/healthz" % port)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        srv.stop()
    return 0


# ---------------- 更新 ----------------
def cmd_update(args):
    host = make_host()
    up = Updater(host, REPO, ASSET, __version__)
    rel = up.check()
    if not rel:
        print("已是最新（%s）。" % __version__)
        return 0
    print("可用版本 %s / %s" % (rel["version"], rel["url"]))
    if not args.yes:
        ans = _ask("现在更新？[y/n]: ", timeout=30)
        if ans != "y":
            return 0
    path = up.apply(rel, workdir())
    print("已更新到 %s：%s" % (rel["version"], path))
    return 0


def cmd_rollback(args):
    host = make_host()
    up = Updater(host, REPO, ASSET, __version__)
    try:
        path = up.rollback(workdir())
    except UpdateError as e:
        print("回滚失败：%s" % e)
        return 1
    print("已回滚到 %s；重启程序生效。" % path)
    return 0


# ---------------- 术语 ----------------
def cmd_terms(args):
    host = make_host()
    user = os.path.join(host.config_dir, "terms.txt")
    from . import glossary as G
    data = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "terms.txt")
    if args.add:
        line = args.add.strip()
        if "=>" not in line and "=" not in line:
            print("写法：术语 => 译法 | 常见错译1, 常见错译2 @@ 语境正则")
            return 2
        os.makedirs(os.path.dirname(user), exist_ok=True)
        with open(user, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        print("已加入：%s" % line)
        return 0
    terms = G.load(data, user)
    print("内置 %d 条 + 自建 %s" % (len(G.load(data)), "有" if os.path.exists(user) else "无"))
    print("合计生效 %d 条" % len(terms))
    return 0


# ---------------- 自检 ----------------
def cmd_doctor(args):
    from . import glossary as G
    print("stlx %s   hostApi %s" % (__version__, HOST_API))
    print("DISPLAY: %s" % (os.environ.get("DISPLAY") or "无（只能 serve）"))
    data = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "terms.txt")
    try:
        print("术语表: %d 条  sha256=%s" % (len(G.load(data)), sha256_file(data)[:16]))
    except OSError:
        print("术语表: 缺失")
    try:
        from .ocr import TesseractOcr
        print("tesseract eng: %s" % ("有" if TesseractOcr().available() else "无"))
    except Exception as e:
        print("tesseract: %s" % e)
    try:
        from .plugins.translate import ArgosBackend
        ArgosBackend()._load()
        print("本地翻译模型: 有（argos en→zh）")
    except Exception:
        print("本地翻译模型: 无（apt/pip 装 argostranslate + en_zh 后用 tools/install-mt.sh）")
    from .hotkey import EvdevHotkey
    print("全局热键 evdev: %s" % ("可用" if EvdevHotkey.usable() else "不可用（回落回车）"))
    from .tkcheck import find_tk_python, tk_ok
    ok = tk_ok(sys.executable)
    print("当前 Tk 开窗: %s（%s）" % ("正常" if ok else "会崩", sys.executable))
    if not ok:
        print("可用的解释器: %s" % (find_tk_python() or "没有"))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="stlx", description="识屏翻译宿主（Linux）")
    ap.add_argument("-V", "--version", action="version", version="stlx " + __version__)
    sub = ap.add_subparsers(dest="cmd")

    r = sub.add_parser("run", help="识屏翻译")
    r.add_argument("--interval", type=float, default=0.9)
    r.add_argument("--max-lines", type=int, default=8)
    r.add_argument("--min-conf", type=float, default=40)
    r.add_argument("--lang", default="eng")
    r.add_argument("--hotkey", choices=["auto", "evdev", "stdin"], default="auto")
    r.add_argument("--yes", action="store_true", help="有新版直接更新")

    s = sub.add_parser("serve", help="只做翻译服务")
    s.add_argument("--port", type=int, default=8732)
    s.add_argument("--yes", action="store_true")

    u = sub.add_parser("update", help="检查并更新")
    u.add_argument("--yes", action="store_true")
    sub.add_parser("rollback", help="回滚到上一版")
    t = sub.add_parser("terms", help="看/加术语")
    t.add_argument("--add", default="")
    sub.add_parser("doctor", help="环境自检")

    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 0
    return {"run": cmd_run, "serve": cmd_serve, "update": cmd_update,
            "rollback": cmd_rollback, "terms": cmd_terms,
            "doctor": cmd_doctor}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
