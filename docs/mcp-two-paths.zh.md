# E-CARGO MCP：先在自己电脑使用，还是给别人远程使用？

截至 2026-12-24，MCP 是独立的检索服务候选，**不是原 Research Copilot 的替代上线版本**。MCP 只找证据、取原文；你已有的 AI 决定怎样提问、追问和回答。不用把自己的模型 API Key 交给 E-CARGO；AI 宿主的账户资格和费用仍由各平台决定。

已经安装实测的包、分支里的独立候选、以及必须等待真实宿主的功能，另列于[版本状态表](mcp-release-status.zh.md)。

| 你想做什么 | 现在的可用程度 |
|---|---|
| 在自己的 Windows 上看检索返回的原文 | **能。** 已验证本机试用包，独立 venv；不需 Docker、数据库、Qwen 或模型 Key。默认虚构资料。 |
| 让自己的 Codex 或 VS Code 本地 AI 调用 | 已有按官方格式生成的本机配置片段，Windows/Linux 官方 SDK 测过实际 argv。你还要自己选择宿主、批准其工具，并完成一次真实宿主调用。片段不含真实文章。 |
| 教授用网页 ChatGPT / Claude 访问 | **尚不可直接用。** 尚无已验证的对外 MCP URL、真实宿主登录或具体材料外传批准。不能把本机地址或旧网站账号当作已连接。 |

## 路径 A：先在自己的电脑试用（建议）

**1.** 用已验证的 `ECARGO-MCP-Local-Trial-73cf201.zip`，在一个新文件夹解压，按包内 `START-HERE.zh.md` 安装 Python 3.12 专用环境。完整 ZIP 的 SHA-256 为 `193dbae865a2919779bde85c2647aaf1f31bd30514f49692ae3fdfdfe15d2ebf`。如依赖不在本机，只有安装阶段需要你允许连接官方 PyPI。使用时不需要后端模型。

**2.** 用包内人工工具直接试问，无需连接任何 AI。在 Windows 的解压目录运行：

```powershell
$Py = '.\.trial\Scripts\python.exe'
& $Py -I -B .\scripts\try_mcp_local_evidence.py --query 'amber' --select 1
```

应返回虚构 Alder 资料的页码、版次、位置及原句。换成未知的虚构 DOI `10.5555/fictional-absent`，应没有结果。这是取证，不是 ChatGPT 的回答。

**3. 可选：** 如果你想接自己的本地 AI，另解压 `ECARGO-MCP-Local-Host-Config-73cf201.zip`，不要覆盖以前的包。新包只含说明、三个互相核验的 helper 和测试，不含新 wheel、模型、真实材料。仍然用第 1 步的同一个已安装虚拟环境，选择与你的实际宿主对应的输出：

```powershell
# 原试用环境不变；把路径改成配套包中实际文件的完整路径
& $Py -I -B 'C:\实际配套包目录\scripts\print_mcp_local_host_config.py' --format codex
& $Py -I -B 'C:\实际配套包目录\scripts\print_mcp_local_host_config.py' --format copilot
# 仅已有旧 Local harness 编辑器配置时
& $Py -I -B 'C:\实际配套包目录\scripts\print_mcp_local_host_config.py' --format vscode-editor-legacy
```

只运行你需要的一个。三个 `print_mcp_local_*.py` 文件必须在同一个配套目录。输出是供你审阅的配置片段，不会读取、覆盖或启动 Codex / VS Code / 原有配置。生成的命令参数使用真实本机绝对路径，可能含你的用户名，不必分享。如果已安装 wheel 不符、helper 被改或路径含有宿主可能展开的变量表达式，程序拒绝生成。

- **Codex：** 检查当前本地 CLI/桌面客户端/IDE 会话支持 stdio 工具。`codex` 输出 TOML 中独立 `mcp_servers` 表。按照[官方配置说明](https://learn.chatgpt.com/docs/extend/mcp)和[配置位置说明](https://developers.openai.com/codex/config-basic)手工添加；先保留现有配置，不重复定义同名表，不自动同意工具。
- **VS Code Copilot：** 根据[当前官方配置参考](https://code.visualstudio.com/docs/agents/reference/mcp-configuration)，新 Copilot harness 选择用户级 Copilot Global 原生配置（`mcpServers`），不要把它贴入旧 `.vscode/mcp.json`。已有独立、老式 Local harness 用户才考虑 `vscode-editor-legacy` 的 `servers` 片段；其官方文档已注明该 Local 路径计划于 2027 年 2 月移除。合并对应单个服务器条目，不替换已有 JSON。工具范围仅 `search`、`fetch`，权限仍由宿主管理。

这些是本机子进程配置，不适用于网页 ChatGPT；解释器和资料必须在实际运行该工具的电脑。远程开发容器或云工作区也不等于你的 Windows。macOS 此版本尚未实机验收。首次在所选 AI 中可请它搜索虚构 Alder 的 `amber`、取回对应 ID、展示原文，再问未知 DOI。检查真实工具记录，不以 AI 声称“连接成功”代替真实调用。这里只允许虚构公开示例，真实论文不得通过替换 `--pack` 或文件来绕过授权。

## 路径 B：让教授用自己的网页 AI（待你选择）

我建议第一次只选 **一个宿主、一个读者、两段明确批准的摘录**，而不是立刻开放整个文献库。

1. **选实际宿主及账号**：你倾向 ChatGPT 还是 Claude？需现场确认账号可添加自定义远端 MCP、工作区许可和实际客户端登记方式。网页连接公共 HTTPS，不可直接使用 A 的本机程序。
2. **选负责登录的身份方和独立测试地址**：核对已有机构 OAuth 服务或 Cloudflare Managed OAuth 是否能可信地识别接收方客户端、读者、受众和范围；若不能，再选择兼容方案。本轮已在 Linux 的独立 PostgreSQL + TLS + 临时授权方真测组合入口，**但绑定本机 127.0.0.1，仍非公网候选的实际部署**。已有私密 Access 网页登录不等于 MCP 的 OAuth 登录。不要在手机聊天/Git/共享链接放凭据。
3. **确认资料版本与许可**：先用虚构材料完成真实宿主登录，再批准向该宿主提供两段经过审查的真实摘录；本机研究允许阅读不自动等于可外传给某个外部平台。当前 26 文献库、受限理论书不自动提供。相同读者如切换宿主，重新审批接收方。
4. **真实私测并验证撤权**：获准账户登录后用实际宿主 search、fetch、核对作者/版次/页码/原文；一个未获准账号应不能获取；撤销具体接收方/读者许可后同一及新会话均不能重新 fetch。已传出的文字不能通过服务器撤权追回。只有实际成功后再考虑扩大开放范围。

详细准备：仓库分支 `feature/mcp-server` 中 [远端验收清单](mcp-remote-pilot-audit.zh.md)、[身份方选择](mcp-issuer-choice.zh.md)、[独立本机管理入口](mcp-managed-local-runtime.md) 和 [三条件对照](../evaluation/mcp_host_pilot_recorder/README.md)。Windows 使用的是独立 73cf201 本机 wheel；[最新 09e46d7 管理轮包](../packaging/mcp_server/MRAdmissionWheel1.md) 运行验收在 POSIX/Linux，包含固定准入上限，Windows 没有用它部署。它也仍不是远端地址。

## 要不要替换原站？现在不建议

先保留原 Research Copilot、数据库和网站不变。从一个可控的新 MCP 入口开始。真正比较教授使用效果时，在同一宿主模型、题目、许可资料与回答预算下开三个新对话：不给材料、直接给材料、用 MCP 检索。记录真实工具调用、引用是否支持、答案完整性、延迟及无法验证的项目。MCP 不会自动提高文献答题正确率：此前开放材料实验发现找到目标论文远不等于取全支持证据。
