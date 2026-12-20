"""全局热键两档。

A：evdev 直接读键盘（需 root，且机器上真有 /dev/input/event*；SSH 会话下依然有效）
B：stdin 回车（无 root、无桌面时的保底手段，任何终端可用）
两档都可绑 Ctrl+G 与 F8 的语义相同。
"""

import os
import sys
import threading

KEY_G = 34
KEY_F8 = 66
KEY_LEFTCTRL = 29
KEY_RIGHTCTRL = 97


class StdInHotkey:
    name = "stdin"

    def __init__(self, on_toggle, on_quit=None):
        self.on_toggle = on_toggle
        self.on_quit = on_quit
        self._stop = threading.Event()
        self._t = None

    def start(self):
        self._t = threading.Thread(target=self._loop, daemon=True)
        self._t.start()
        return self

    def _loop(self):
        while not self._stop.is_set():
            try:
                line = sys.stdin.readline()
            except Exception:
                return
            if line == "":
                return
            s = line.strip().lower()
            if s in ("q", "quit", "exit"):
                if self.on_quit:
                    self.on_quit()
                return
            self.on_toggle()

    def stop(self):
        self._stop.set()


class EvdevHotkey:
    name = "evdev"

    def __init__(self, on_toggle, audit=None, devices=None):
        self.on_toggle = on_toggle
        self.audit = audit
        self.devices = devices
        self._stop = threading.Event()
        self._threads = []

    @staticmethod
    def usable():
        try:
            import evdev  # noqa: F401
        except Exception:
            return False
        try:
            names = os.listdir("/dev/input")
        except OSError:
            return False
        for n in names:
            if n.startswith("event") and os.access("/dev/input/" + n, os.R_OK):
                return True
        return False

    def start(self):
        import evdev
        paths = self.devices
        if not paths:
            paths = ["/dev/input/" + n for n in sorted(os.listdir("/dev/input"))
                     if n.startswith("event") and os.access("/dev/input/" + n, os.R_OK)]
        for p in paths:
            t = threading.Thread(target=self._watch, args=(p,), daemon=True)
            t.start()
            self._threads.append(t)
        if self.audit:
            self.audit.log("hotkey_start", ok=True, note="evdev x%d" % len(paths))
        return self

    def _watch(self, path):
        import evdev
        from evdev import ecodes
        try:
            dev = evdev.InputDevice(path)
        except Exception:
            return
        ctrl = False
        try:
            for ev in dev.read_loop():
                if self._stop.is_set():
                    return
                if ev.type != ecodes.EV_KEY:
                    continue
                if ev.code in (KEY_LEFTCTRL, KEY_RIGHTCTRL):
                    ctrl = ev.value > 0
                elif ev.value == 1 and (ev.code == KEY_F8 or (ev.code == KEY_G and ctrl)):
                    self.on_toggle()
        except Exception:
            return

    def stop(self):
        self._stop.set()


def pick(on_toggle, audit=None):
    if EvdevHotkey.usable():
        return EvdevHotkey(on_toggle, audit=audit)
    return StdInHotkey(on_toggle)
