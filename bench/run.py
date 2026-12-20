"""学术/IT 翻译命中率基准。

口径：一句英文里出现了术语表的词，译文就必须出现该术语的规范译法（术语校正后）。
同时给出「关掉术语表」的裸模型基线，用来衡量术语表到底救了多少。
"""

import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from stlx import glossary as G  # noqa: E402
from stlx.host import Host  # noqa: E402
from stlx.plugins.translate import ArgosBackend, TranslatePlugin  # noqa: E402

SPEC = os.environ.get("SPEC_DIR") or os.path.join(os.path.dirname(ROOT),
                                                  "screen-translate-spec")


def load_terms():
    return G.load(os.path.join(SPEC, "terms", "terms.txt"))


def main():
    with open(os.path.join(HERE, "items.json"), encoding="utf-8") as f:
        items = json.load(f)
    terms = load_terms()
    by_en = {t.en.lower(): t for t in terms}
    be = ArgosBackend()
    host = Host(config_dir=os.path.join(HERE, ".cfg"))
    plug = TranslatePlugin(terms_path=os.path.join(SPEC, "terms", "terms.txt"))
    host.register(plug)
    plug.start(host)
    rows = []
    t0 = time.time()
    for it in items:
        src = it["en"]
        raw = be.translate([src])[0]
        fixed = plug.translate([src])[0]
        want = [by_en[t.lower()] for t in it["terms"] if t.lower() in by_en]
        assert len(want) == len(it["terms"]), "基准里的术语不在词表：%s" % (
            set(it["terms"]) - set(by_en))
        raw_hits = [w for w in want if w.zh in raw]
        fix_hits = [w for w in want if w.zh in fixed]
        rows.append({"id": it["id"], "en": src, "raw": raw, "fixed": fixed,
                     "want": [w.zh for w in want],
                     "raw_hit": len(raw_hits), "fix_hit": len(fix_hits)})

    total = sum(len(r["want"]) for r in rows)
    raw_rate = sum(r["raw_hit"] for r in rows) / total
    fix_rate = sum(r["fix_hit"] for r in rows) / total
    out = {"items": len(rows), "terms": total,
           "raw_hit_rate": round(raw_rate, 4),
           "glossary_hit_rate": round(fix_rate, 4),
           "seconds": round(time.time() - t0, 1),
           "misses": [{"id": r["id"], "want": r["want"], "fixed": r["fixed"]}
                      for r in rows if r["fix_hit"] < len(r["want"])]}
    with open(os.path.join(HERE, "report.json"), "w", encoding="utf-8") as f:
        json.dump({"summary": out, "rows": rows}, f, ensure_ascii=False, indent=1)

    print("句子 %d 条 / 术语点 %d 个" % (out["items"], out["terms"]))
    print("裸模型命中率      %.1f%%" % (raw_rate * 100))
    print("加术语表命中率    %.1f%%" % (fix_rate * 100))
    print("耗时 %.1fs" % out["seconds"])
    for m in out["misses"]:
        print("  未中 %s 需要 %s → %s" % (m["id"], "/".join(m["want"]), m["fixed"]))
    return 0 if fix_rate >= 0.95 else 1


if __name__ == "__main__":
    sys.exit(main())
