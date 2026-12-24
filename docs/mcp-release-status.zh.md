# MCP 版本状态：哪些已经能安装，哪些只验收了候选？

2026-12-24 开发状态，三层范围不能混用。分支 `feature/mcp-server` 是研发版本；提交 SHA 不是已安装产品的发行号。原 Research Copilot 网站继续使用原来的服务，MCP 没有对公网发布。

## 1. 已实机安装和验证的固定包

| 固定快照 | 怎么使用 | 实际验证与限制 |
|---|---|---|
| `ECARGO-MCP-Local-Trial-73cf201.zip`，本机 wheel `1.0.0+git.73cf201762f6` | Windows 首选。独立 Python 3.12 venv，先用人工试问，默认虚构资料 | Windows/Linux 实际安装、两协议握手、search/fetch 精确证据、撤权、未知来源、无模型。无服务器、数据库、Docker 或商业宿主连接；不包含论文。不适用于网页远程连接。 |
| `ECARGO-MCP-Local-Host-Config-73cf201.zip`，独立配套脚本 | 可选，指向上一个已核验的本机 venv。只打印你所选的 Codex TOML 或 Copilot JSON | 全部三个格式的实际字面 argv 与 SDK stdio 在 Windows/Linux 独立验收。不是新的 wheel 或真实商业客户端安装。不能替换语料、不能读取/修改现有客户端配置。详见 [CCD3](../evaluation/mcp_local_host_config/README.md)。 |
| `MCP-Managed-Local-Operator-e407699.zip`，POSIX wheel `1.0.0+git.e407699ef3db` | 仅需要独立管理环境的操作者，不是 Windows 入门包 | Linux 独立原生 PostgreSQL16 + pgvector、真实本机 HTTPS TLS、模拟发行方的 token 内省、SDK 工具与撤权、两个读者隔离、拒绝权限过宽的数据库角色，并验证清理。默认禁用，仍限 127.0.0.1；不能给网页宿主直接用。有意不叫它远端发布版。详见 [MRRuntimeWheel1](../packaging/mcp_server/MRRuntime1.md)。 |
| `MCP-Managed-Local-Operator-09e46d7-Verified.zip`，POSIX wheel `1.0.0+git.09e46d787781` | 新的独立 Linux 管理候选，不覆盖旧包；不用于普通 Windows 试用 | 在独立Linux实机包再次验证17边界、45内省POST、20真实SDK工具、10回执、8控制；另验收慢合成授权方8并发上限、12临时503同一轮重试、撤权/其他读者、取消/异常与清理。仍限127.0.0.1，不是公网或真实AI部署。详见 [MRAdmissionWheel1](../packaging/mcp_server/MRAdmissionWheel1.md)。 |

原始试用 ZIP 与轮包未因源码迭代而悄悄变更。使用及校验方法见[两路径指南](mcp-two-paths.zh.md)与[本机试用包复建说明](mcp-reproduce-local-trial.md)。

## 2. 分支中已独立验证的工程和研究候选

- 已有独立 SQL 证据服务、词法 / 可选本地向量混合检索以及版本化 search/fetch/回执。实际协议、权限和检索测试在独立资料/合成夹具上执行，不连原数据库。受保护的具体接收方 profile 必须显式开启；普通 principal 模式不能用于多个接收宿主。
- 已有受保护 HTTP 的实际本机 managed-issuer 组合入口和候选操作员轮包。慢合成授权方 12/16 并发对照源码及新装09e46d7版本均峰值限8，12个临时503逐个重试回到原应有200/401；不缓存/放宽每次权限核验，旧包不覆盖。没有生产速度提升的声明。见[源码结果](../evaluation/mcp_managed_admission/README.md)和[独立安装结果](../packaging/mcp_server/MRAdmissionWheel1.md)。
- 离线公共配置预检、OAuth 工具描述及两代协议实测能减少第一次真实连接中的不兼容，但未验证真实 IdP/账号。试用包不包含可使用的远程 URL 或秘密。
- 两次正式长稳都因云执行器断连前提前停止。只确认第一遍 6 样本/25 分钟/34 调用、第二遍首个样本/5 调用；后续服务状态和原进程优雅清理不可核验，不是完成长期运行，也不能据此诊断产品故障。另行短时独立组合测验正常清理。见[第一次](../evaluation/mcp_wheel_soak/RECOVERY.md)及[第二次](../evaluation/mcp_wheel_soak/SOAK2-RECOVERY.md)。
- 固定许可材料的独立比较证明“找到论文”与“取够支持答案的证据”差别明显。未运行 GPT/Qwen 生成；没有论文问答准确率、历史最佳算法超越或已证明 E-CARGO 优化 RAG 的结论。详见[证据评分](mcp-evidence-scorecard.md)。

## 3. 必须由真实宿主、身份服务、材料许可一起验证

未完成：真实宿主账户资格与登录、真实受信客户端绑定、外部 canonical HTTPS/私有入口、指定读者和指定宿主的精确摘录外传批准、真实调用与撤权，以及用户实际回答质量。不要把本机样例、旧网站登录、模拟用户/证书或能打开的网页当成通过。第一轮建议选一个宿主、一个读者、两段明确获准的摘录，并保留旧站。真实外部权限和地址必须另行批准，参照[远端私测清单](mcp-remote-pilot-audit.zh.md)。
