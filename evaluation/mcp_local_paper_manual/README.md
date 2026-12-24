# 两篇真实论文的本机人工检索试用

这是**本机人类验收**，不是商业 AI host 或正式网站连接，也不是对外传输授权。
仅允许 J3 中固定核验的两份 CC BY 4.0 出版商 PDF 各一段第一页正文；
没有全文索引、生成回答、服务器端口、对外 MCP 连接、API Key、数据库或网络服务。
采用当前已核验 wheel `ecargo-evidence-local==1.0.0+git.d2b119bb1884`、MCP 2.4.1、pypdf 6.21.4。
此目录只包含代码和元数据，不包含论文或摘录；PDF 由操作者自己合法取得。
两篇原始 DOI 10.3390/app162010298 和 10.3390/buildings13020482，其他版本会被拒绝。

## Windows PowerShell

在已安装上述 wheel 的独立 Python 3.12 venv 中准备 pypdf 6.21.4（如还没有，使用经过核验的官方离线 wheel 安装）：
```powershell
.\.venv\Scripts\python.exe -m pip install --no-index "C:\path\pypdf-6.21.4-py3-none-any.whl"
.\.venv\Scripts\python.exe .\manual.py --agra-pdf "C:\local\agra.pdf" --training-pdf "C:\local\training.pdf" --dry-run
```
将路径替换为本机真实文件。不要用网络共享盘、云端占位文件或其他主体的资料。
Dry-run 仅显示两个版本、摘录哈希、证据ID和确认摘要，不显示原文。
本人确认只在本机阅读该确切两段后，复制 dry-run 的 `local_human_confirmation` 值：
```powershell
.\.venv\Scripts\python.exe .\manual.py --agra-pdf "C:\local\agra.pdf" --training-pdf "C:\local\training.pdf" --confirm "LOCAL-HUMAN-ONLY:<实际摘要>"
```
输入一个英文自然语言问题，例如 “How does adaptive group role assignment reduce project makespan, in 10.3390/app162010298?”
返回候选列表，默认获取第一条原文。可用 `--select 2` 获取第二条、`--select 0` 仅列。
原文中不可打印的字符会转义；内容相关不代表支持问题的完整答案。
查询和摘录不写文件，但终端历史/滚屏可能保留；请勿复制到未获授权的外部 host。
本机同一 OS 用户本来就能读取这些 PDF，本软件不能物理阻止人工复制。
没有可外转 pack、外部 transfer grant 或复用的认证令牌。普通外传 repository 在每次校验都必须显示零证据；
仅显式确认后同一进程的不可序列化 capability 允许本机人工显示。
真实host仍需另行批准并绑定接收方权限。

## Linux and test

Use the same arguments under the isolated environment's Python; replace Windows paths with actual absolute local paths.
The checksum, source edition, locator and evidence identity are revalidated for every search/fetch; wrong edition, missing or incorrect confirmation, unknown DOI and absent approval fail closed.
The installed wheel's real `EvidenceService` and official in-process MCP Client use the same search/fetch tool definitions with cache disabled. No HTTP/stdio server is launched.

```sh
python test_manual.py --agra-pdf /absolute/agra.pdf --training-pdf /absolute/training.pdf
```
Ten actual Linux cases passed, including two natural-language questions without DOI (both selected the intended exact excerpt) and real same-session search followed by temporary PDF replacement/removal (subsequent fetch and search denied). The ordinary external repository continued returning zero evidence. Dependency pypdf 6.21.4 was copied from the separately verified installed local package to a temporary isolated import overlay; no network install occurred. Actual Windows trial of this helper not yet performed.
