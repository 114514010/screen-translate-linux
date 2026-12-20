# stlx — 识屏翻译宿主（Linux 端）

屏幕上的英文，原位盖成中文。宿主只管插件加载、审计、自更新；翻译和识屏都是插件。
英→中单向，不联网也能跑（本地微型模型，CPU 即可，不需要显卡）。

## 装

```bash
sudo apt install python3-tk python3-pil tesseract-ocr tesseract-ocr-eng imagemagick
python3 -m pip install -e .          # 或直接用源码目录跑 python3 -m stlx
bash tools/install-mt.sh             # 装本地翻译模型（约 100MB，装完可离线）
python3 -m stlx doctor               # 自检：显示/OCR/模型/热键
```

术语表不放在本仓库：构建期 `tools/sync-spec.py` 从 `screen-translate-spec` 拉取并校验 sha256。

## 用

```bash
python3 -m stlx run                  # 识屏翻译（需要图形界面）
python3 -m stlx run --interval 0.6   # 刷新更快
python3 -m stlx serve                # 没有桌面时：只当翻译服务（127.0.0.1:8732）
python3 -m stlx terms --add "agent => 智能体 | 代理商"
```

- 热键：`Ctrl+G` / `F8` 开关键（读 `/dev/input` 需要 root）；没有权限时退化成终端里回车开关键。
- 译文贴在原文所在行，滚动跟着重排；屏幕上没有英文时自动收起。
- 更新：每次启动先问 GitHub 有没有新版，有就下载、校验 sha256、切目录，告知一句。`stlx rollback` 回滚上一版。

## 插件

外部插件放 `~/.config/stlx/plugins/<id>/plugin.json`，字段见 `spec/schema/plugin.schema.json`：

```json
{"id": "ocr-tesseract", "version": "0.1.0", "hostApi": "1.0",
 "entry": "my_mod:MyPlugin", "capabilities": ["ocr"]}
```

宿主给插件的能力：`translate` / `ocr` / `overlay`；`hostApi` 主版本必须一致，小版本不得高于宿主。

## 结构

| 路径 | 作用 |
| --- | --- |
| `stlx/host.py` | 插件注册、能力表、配置、HTTP（不跟随重定向、64KB 上限） |
| `stlx/updater.py` | 自更新：查 release、semver 比较、sha256、安全解包、切换/回滚 |
| `stlx/capture.py` | X11 截屏（`import` 子进程，避免和 Tk 抢 X 连接） |
| `stlx/ocr.py` | tesseract 按行聚合，深底白字自动反色 |
| `stlx/overlay.py` | 原位覆盖：按行框贴中文，暗底白字，可整体开关 |
| `stlx/pipeline.py` | 一帧：截屏→识别→翻译→贴字，去重、防自我识别 |
| `stlx/plugins/translate.py` | 翻译插件：服务→本地模型→仅术语 三层回落 + 术语约束翻译 |
| `stlx/server.py` | 服务模式 HTTP（绑 127.0.0.1，必须带 token） |
| `stlx/tkcheck.py` | 探测哪个 Python 的 Tk 能真开窗（自编 Python 常崩） |

## 测

```bash
SPEC_DIR=../screen-translate-spec python3 -m pytest tests -q   # 32 项，含真屏幕端到端
SPEC_DIR=../screen-translate-spec python3 bench/run.py         # 学术/IT 命中率基准
```

端到端测试会自起一台 Xvfb：开一个英文窗口 → 截屏 → 识别 → 翻译 → 贴字 → 再截屏用中文 OCR 验回来。

## 已知限制

- 只在 X11 上验证过；Wayland 下截屏受合成器限制（多数发行版需要额外授权），未适配。
- 全局热键走 evdev 需要 root；普通用户只能用回车触发。
- 本地微型模型对长句语序一般，术语靠词表强制注入保证；长段落建议配 `serve` 用更强的引擎。
