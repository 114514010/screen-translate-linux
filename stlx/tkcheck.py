"""跑一个最小的 Tk 窗口，确认当前 Python 的 Tk 能真的把窗口放到屏幕上。

有些自建 Python（比如 /opt 下自己编的那份）Tk 链接错位，一开窗就 xcb 断言崩，
这种崩溃发生在 C 层，Python 里 try/except 抓不住，只能拿子进程探。
"""

import os
import subprocess
import sys

PROBE = (
    "import PIL, tkinter as tk;"
    "r=tk.Tk();r.geometry('220x70+0+0');"
    "tk.Label(r,text='Hello 中文 test',font=('DejaVu Sans',16)).pack();"
    "r.update_idletasks();r.update();"
    "r.after(150,r.destroy);r.mainloop();"
    "print('tk-ok')"
)


def candidates():
    out = []
    if os.environ.get("STLX_PY"):
        out.append(os.environ["STLX_PY"])
    out.append(sys.executable)
    out.append("/usr/bin/python3")
    return [p for p in dict.fromkeys(out) if p]


def tk_ok(python=None, timeout=20):
    python = python or sys.executable
    try:
        r = subprocess.run([python, "-c", PROBE], capture_output=True, text=True,
                           timeout=timeout, env=dict(os.environ))
        return r.returncode == 0 and "tk-ok" in (r.stdout or "")
    except (OSError, subprocess.SubprocessError):
        return False


def find_tk_python():
    """返回第一个 Tk 正常的解释器路径；都不行返回 None。"""
    for p in candidates():
        if tk_ok(p):
            return p
    return None
