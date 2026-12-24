# E-CARGO MCP 本机试用

**这是什么：** 在你自己的电脑上验证 AI 客户端能发现两个只读工具：`search` 找候选，`fetch` 取回一段证据及出处。试用包只有虚构数据，不含论文、私库或真实用户授权。**不需要模型 API Key、Qwen、Docker 或公网网址**。这不是安装 ChatGPT 网页插件，也不会自动更改本机 AI 客户端配置。

## Windows：先验证，不改系统

1. 将交付 ZIP 解压到自己的用户文件夹。包内的 `ecargo-mcp-local-kit-v2-d2b119bb1884.zip` 为源码试用包（SHA‑256：`e655c5d0e00795b1b3d049b9d44f69e969917ff1ca27d15a3e135abca4a9443d`）。在 PowerShell 用 `Get-FileHash .\ecargo-mcp-local-kit-v2-d2b119bb1884.zip` 与之逐字核对，再把这个内部 ZIP 解压到一个新文件夹。
2. 在新文件夹（含 `verify.py` 和 `ci_smoke.py`）打开 PowerShell：
   ```powershell
   py -3.12 -B verify.py
   ```
   这一步只验证文件内容。若 Windows 没有 Python 3.12，先不要改系统或替换别的 Python，改用已有的兼容环境。
3. **任选一种实测方式，不需管理员权限。** 若已准备匹配 Windows 版本的依赖 wheel 目录，纯离线：
   ```powershell
   py -3.12 -B ci_smoke.py --wheel-dir "C:\你的目录\已核验的Windows依赖"
   ```
   如果你同意此次从官方 PyPI 下载固定版本依赖，可改为：
   ```powershell
   py -3.12 -B ci_smoke.py --online
   ```
   自动测试使用临时隔离环境；结束后删除临时目录，不安装到全局。输出中 `status: passed` 表示官方 MCP SDK 成功调用本地工具，并验证取证、无结果与撤权等行为。它不表示公开远程服务或宿主模型已连上。
4. **要连接你自己的支持 stdio 的桌面 AI 客户端，再做此步。** 按内部包 `README.md` 的持久化虚拟环境配置，指向你控制的 `python.exe`、源码与资料包。也可用随附标准 wheel 安装 `ecargo-evidence-local` 命令（安装指南见同包 `LOCAL-WHEEL.md`）。先用虚构资料、主体 `local-demo`。不要把私有论文、数据库地址、token 或整份 .env 放入客户端。

该快照：`d2b119bb1884370b2359f0b859f37ff9f139ad2b`。wheel SHA‑256：`f2565fad05b74f86754dea55845992d6f56f3f11d7c3b4ceb00dce46600b6a36`。两个文件均从该提交独立构建两遍、逐字节一致。不同提交的旧版 v2 同样是 v2 格式，但文件哈希不同，不能混用验收结果。去官方网站连接仍需独立 HTTPS、真实身份方、目标宿主和材料许可；此包不开放任何远程地址。
