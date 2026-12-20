#!/usr/bin/env bash
# 装本地微型机器翻译模型（en→zh，CTranslate2 int8，CPU 够跑，不需要显卡）
# 模型约 100MB；装完 stlx doctor 里「本地翻译模型」应显示「有」
set -euo pipefail
PY="${PYTHON:-python3}"
echo "==> 安装 ctranslate2 / argostranslate（$PY）"
"$PY" -m pip install --quiet --upgrade "argostranslate>=1.9" "ctranslate2>=4"
echo "==> 下载并安装 en→zh 语言包"
"$PY" - <<'PY'
import argostranslate.package as P
P.update_package_index()
pkgs = [p for p in P.get_available_packages()
        if p.from_code == "en" and p.to_code == "zh"]
if not pkgs:
    raise SystemExit("没有 en→zh 语言包")
P.install_from_path(pkgs[0].download())
print("已安装", pkgs[0].from_code, "->", pkgs[0].to_code)
PY
echo "==> 自检"
"$PY" -m stlx doctor
