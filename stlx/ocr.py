"""Tesseract OCR：输出按行聚合的文本框，供覆盖层逐行原位贴中文。"""

import os
import subprocess
import tempfile

from PIL import ImageOps


class OcrError(Exception):
    pass


class TesseractOcr:
    def __init__(self, lang="eng", psm=6, min_conf=40, binary="tesseract",
                 auto_invert=True):
        self.lang = lang
        self.auto_invert = auto_invert
        self.psm = psm
        self.min_conf = min_conf
        self.binary = binary

    def available(self):
        try:
            out = subprocess.run([self.binary, "--list-langs"], capture_output=True,
                                 timeout=5, text=True)
            return self.lang in (out.stdout or "")
        except (OSError, subprocess.SubprocessError):
            return False

    def ocr(self, img):
        """返回 [{'text','box':(x,y,w,h),'conf'}]，按行从上到下。"""
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            path = f.name
        try:
            img = self._maybe_invert(img)
            img.save(path, "PNG")
            cmd = [self.binary, path, "stdout", "-l", self.lang, "--psm", str(self.psm), "tsv"]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            if r.returncode != 0:
                raise OcrError((r.stderr or "tesseract 失败").strip()[:200])
            return self.parse_tsv(r.stdout)
        except subprocess.SubprocessError as e:
            raise OcrError("OCR 超时或中断：%s" % e)
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass

    def _maybe_invert(self, img):
        """深底白字的界面（暗色主题/我们自己的覆盖层）先反色，否则 tesseract 读不出来。"""
        if not self.auto_invert:
            return img
        g = img.convert("L")
        hist = g.histogram()
        total = sum(hist) or 1
        mean = sum(i * n for i, n in enumerate(hist)) / total
        if mean < 90:
            return ImageOps.invert(img.convert("RGB"))
        return img

    def parse_tsv(self, tsv):
        lines = {}
        order = []
        rows = tsv.splitlines()
        if not rows:
            return []
        head = rows[0].split("\t")
        idx = {k: i for i, k in enumerate(head)}
        need = ("left", "top", "width", "height", "conf", "text", "block_num", "par_num", "line_num")
        if any(k not in idx for k in need):
            return []
        for row in rows[1:]:
            c = row.split("\t")
            if len(c) < len(head):
                continue
            word = c[idx["text"]].strip()
            if not word:
                continue
            try:
                conf = float(c[idx["conf"]])
            except ValueError:
                continue
            if conf < self.min_conf:
                continue
            key = (c[idx["block_num"]], c[idx["par_num"]], c[idx["line_num"]])
            x, y = int(c[idx["left"]]), int(c[idx["top"]])
            w, h = int(c[idx["width"]]), int(c[idx["height"]])
            if key not in lines:
                lines[key] = {"words": [], "x0": x, "y0": y, "x1": x + w, "y1": y + h,
                              "conf": conf}
                order.append(key)
            ln = lines[key]
            ln["words"].append((x, word))
            ln["x0"] = min(ln["x0"], x)
            ln["y0"] = min(ln["y0"], y)
            ln["x1"] = max(ln["x1"], x + w)
            ln["y1"] = max(ln["y1"], y + h)
        out = []
        for key in order:
            ln = lines[key]
            words = [w for _, w in sorted(ln["words"])]
            text = " ".join(words).strip()
            if len(text) < 2 or not any(ch.isalpha() for ch in text):
                continue
            out.append({"text": text,
                        "box": (ln["x0"], ln["y0"], ln["x1"] - ln["x0"], ln["y1"] - ln["y0"]),
                        "conf": ln["conf"]})
        out.sort(key=lambda d: (d["box"][1], d["box"][0]))
        return out
