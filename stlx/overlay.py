"""覆盖层：A 方案原位覆盖。按 OCR 行框贴中文，跟着画面走。

X11 没有逐像素透明，用「小块深底 + 全局 alpha」的悬浮窗池实现：
窗口只覆盖有文字的区域，不遮整屏；滚动后位置逐帧重排。
"""

import queue
import tkinter as tk

BG = "#0b0b0b"
FG = "#ffffff"
HINT = "#7a7a7a"


class Overlay:
    def __init__(self, size=(1920, 1080), max_boxes=8, alpha=0.88,
                 font="Noto Sans CJK SC", auto_quit_ms=None):
        self.size = size
        self.max_boxes = max_boxes
        self.alpha = alpha
        self.font_family = font
        self._q = queue.Queue(maxsize=8)
        self._pool = []
        self._shown = 0
        self._root = None
        self._visible = False
        self._extra = []
        self.auto_quit_ms = auto_quit_ms

    # ---- 线程安全入口 ----
    def show(self, items):
        self._push(("show", items or []))

    def hide(self):
        self._push(("hide", None))

    def toggle(self):
        self._push(("toggle", None))

    def note(self, text):
        """在左下角显示一行状态（热键提示/更新告知）。"""
        self._push(("note", text))

    def _push(self, msg):
        try:
            self._q.put_nowait(msg)
        except queue.Full:
            try:
                self._q.get_nowait()
            except queue.Empty:
                pass
            try:
                self._q.put_nowait(msg)
            except queue.Full:
                pass

    # ---- Tk 主循环（必须主线程） ----
    def run(self):
        self._root = tk.Tk()
        self._root.withdraw()
        self._root.after(60, self._pump)
        if self.auto_quit_ms:
            self._root.after(self.auto_quit_ms, self._root.quit)
        self._root.mainloop()

    def _pump(self):
        try:
            while True:
                kind, payload = self._q.get_nowait()
                if kind == "show":
                    self._render(payload)
                    self._visible = True
                elif kind == "hide":
                    self._clear()
                    self._visible = False
                elif kind == "toggle":
                    if self._visible:
                        self._clear()
                        self._visible = False
                    else:
                        self._visible = True
                elif kind == "note":
                    self._note(payload)
        except queue.Empty:
            pass
        self._root.after(60, self._pump)

    def _ensure(self, n):
        while len(self._pool) < n:
            w = tk.Toplevel(self._root)
            w.overrideredirect(True)
            try:
                w.attributes("-topmost", True)
                w.attributes("-alpha", self.alpha)
            except tk.TclError:
                pass
            lbl = tk.Label(w, bg=BG, fg=FG, justify="left", anchor="nw",
                           font=(self.font_family, 11), wraplength=400, padx=6, pady=3)
            lbl.pack(fill="both", expand=True)
            self._pool.append((w, lbl))

    def _render(self, items):
        items = items[:self.max_boxes]
        self._ensure(len(items))
        for i, (w, lbl) in enumerate(self._pool):
            if i >= len(items):
                w.withdraw()
                continue
            it = items[i]
            x, y, bw, bh = it["box"]
            size = max(9, min(22, int(bh * 0.6)))
            if it.get("font_size"):
                size = it["font_size"]
            lbl.configure(text=it["text"], wraplength=max(80, int(bw * 1.6)),
                          font=(self.font_family, size))
            w.update_idletasks()
            ww = max(bw + 8, lbl.winfo_reqwidth())
            wh = max(bh, lbl.winfo_reqheight())
            w.geometry("%dx%d+%d+%d" % (ww, wh, max(0, x - 4), max(0, y - 2)))
            w.deiconify()
            w.lift()
        self._shown = len(items)

    def _clear(self):
        for w, _ in self._pool:
            w.withdraw()
        self._shown = 0

    def _note(self, text):
        if not text:
            for w in self._extra:
                w.destroy()
            self._extra = []
            return
        if not self._extra:
            w = tk.Toplevel(self._root)
            w.overrideredirect(True)
            try:
                w.attributes("-topmost", True)
                w.attributes("-alpha", 0.9)
            except tk.TclError:
                pass
            lbl = tk.Label(w, bg=BG, fg=HINT, font=(self.font_family, 10), padx=8, pady=4)
            lbl.pack()
            self._extra = [w]
        w = self._extra[0]
        w.winfo_children()[0].configure(text=text)
        w.update_idletasks()
        w.geometry("+16+%d" % (self.size[1] - 56))
        w.deiconify()
        w.lift()

    @property
    def shown(self):
        return self._shown

    @property
    def visible(self):
        return self._visible
