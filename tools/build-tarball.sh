#!/usr/bin/env bash
# 打出可被自动更新识别的安装包：stlx-linux-x86_64.tar.gz（资产名固定，见 spec/update-api）
set -euo pipefail
cd "$(dirname "$0")/.."
VER="$(${PYTHON:-python3} -c 'import stlx;print(stlx.__version__)')"
OUT="dist"
NAME="stlx-linux-x86_64.tar.gz"
rm -rf "$OUT/stage" && mkdir -p "$OUT/stage/stlx"
cp -r stlx/*.py stlx/plugins stlx/data "$OUT/stage/stlx/"
cp README.md SECURITY.md LICENSE "$OUT/stage/" 2>/dev/null || true
tar -C "$OUT/stage" -czf "$OUT/$NAME" stlx README.md SECURITY.md LICENSE 2>/dev/null \
  || tar -C "$OUT/stage" -czf "$OUT/$NAME" stlx
rm -rf "$OUT/stage"
SIZE=$(stat -c%s "$OUT/$NAME")
SHA=$(sha256sum "$OUT/$NAME" | cut -d' ' -f1)
echo "版本 $VER"
echo "产物 $OUT/$NAME  ${SIZE} 字节"
echo "sha256: $SHA"
cat <<TXT

发布时把这段贴进 release 说明（更新器就靠它校验）：
sha256: $SHA
TXT
