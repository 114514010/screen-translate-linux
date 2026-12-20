# 安全说明（Linux 端）

对应审计包里反复出现的坑，逐条落到代码位置。

| # | 风险 | 处理 | 位置 |
| --- | --- | --- | --- |
| 1 | 兜底下载只校验文件头 | 只认仓库 release 资产，必须 sha256 精确匹配，缺失即拒绝安装 | `stlx/updater.py` `apply()` |
| 2 | 更新包路径穿越 | 解包前逐个成员检查：绝对路径、`..`、符号/硬链接、设备文件、总量上限一律拒 | `stlx/updater.py` `_safe_extract()` |
| 3 | 跟随任意跳转 == SSRF | 更新只允许 https，且跳转目标必须在 GitHub 域名白名单内 | `stlx/host.py` `_host_ok()` / `_SafeRedirect` |
| 4 | 本地 HTTP 无鉴权 | 只绑 `127.0.0.1`，必须 `X-Auth-Token`（随机 48 hex，0600 存盘） | `stlx/server.py` |
| 5 | 请求体打爆内存 | body ≤64KB、条数 ≤64、单条 ≤2000 字符 | `stlx/server.py` |
| 6 | 反序列化 RCE | 全流程只用 `json`，不碰 pickle/yaml | 全局 |
| 7 | 插件任意执行 | 只从 `~/.config/stlx/plugins/<id>` 加载，`plugin.json` 必填字段校验、hostApi 主版本必须匹配、id 撞车拒载 | `stlx/host.py` `load_manifest()` |
| 8 | 词表投毒/失控 | 读入 512KB 上限、最多 4000 行、单行 400 字符、术语 120 字符 | `stlx/glossary.py` |
| 9 | 审计日志记录原文 | 只记元数据（事件、插件 id、体积、耗时），不含被翻译文本 | `stlx/audit.py` |
| 10 | 日志无限增长 | 256KB 滚动，保留一份 `.1` | `stlx/audit.py` |
| 11 | 截图/译文落盘 | 截屏走临时文件，用完立即删除；译文只在内存 | `stlx/capture.py` |
| 12 | 依赖不锁版本 | 运行期依赖只有 Pillow 与 tesseract；`install-mt.sh` 锁最低版本 | `tools/install-mt.sh` |

## 报告

发现安全问题请开 issue，不要公开 PoC 细节。
