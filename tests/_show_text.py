"""测试用：开一个白底窗口显示一行英文，等测试截完屏自己退出。"""

import sys
import tkinter as tk

text = sys.argv[1] if len(sys.argv) > 1 else "Hello world"
ms = int(sys.argv[2]) if len(sys.argv) > 2 else 6000

root = tk.Tk()
root.geometry("900x110+40+40")
root.configure(bg="white")
tk.Label(root, text=text, bg="white", fg="black",
         font=("DejaVu Sans", 22), wraplength=860, justify="left").pack(padx=12, pady=12)
root.attributes("-topmost", True)
root.after(ms, root.destroy)
root.mainloop()
