"""X11 截屏。

默认走 ImageMagick `import` 子进程：截屏在独立进程里完成，不和 Tk 抢同一条
X 连接（同进程里 Tk + 直接 X 抓屏在多线程下会互相踩），也避开各家 Tk 的坑。
没有 `import` 时回落到 PIL.ImageGrab。
"""

import os
import subprocess
import tempfile

try:
    from PIL import Image, ImageGrab
except ImportError:  # pragma: no cover
    Image = None
    ImageGrab = None


class CaptureError(Exception):
    pass


class X11Capture:
    def __init__(self, display=None, scale=1.0, method="auto"):
        self.display = display or os.environ.get("DISPLAY", ":0")
        self.scale = scale
        self.method = method

    def _use_import(self):
        if self.method == "import":
            return True
        if self.method == "pil":
            return False
        from shutil import which
        return which("import") is not None

    def grab(self, bbox=None):
        if self._use_import():
            img = self._grab_import(bbox)
        else:
            img = self._grab_pil(bbox)
        return self._post(img)

    def _grab_import(self, bbox):
        env = dict(os.environ, DISPLAY=self.display)
        fd, path = tempfile.mkstemp(suffix=".png")
        os.close(fd)
        try:
            subprocess.run(["import", "-window", "root", path],
                           env=env, check=True, timeout=8,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            img = Image.open(path).convert("RGB")
            img.load()
        except (OSError, subprocess.SubprocessError) as e:
            raise CaptureError("截屏失败：%s" % e)
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass
        return img.crop(bbox) if bbox else img

    def _grab_pil(self, bbox):
        if ImageGrab is None:
            raise CaptureError("既没有 import 也没有 Pillow，无法截屏")
        try:
            return ImageGrab.grab(bbox=bbox, xdisplay=self.display)
        except TypeError:
            return ImageGrab.grab(bbox=bbox)
        except Exception as e:
            raise CaptureError("截屏失败：%s" % e)

    def _post(self, img):
        if img.mode != "RGB":
            img = img.convert("RGB")
        if self.scale and self.scale != 1.0:
            w, h = img.size
            img = img.resize((int(w * self.scale), int(h * self.scale)))
        return img
