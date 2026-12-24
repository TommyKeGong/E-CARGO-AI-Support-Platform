# 第一次远程 MCP 私测：先核对配置，不等于已经连接

截至 2026-12-24，本机试用包已实际通过 Windows/Linux 测试，但 ChatGPT/Claude 的远程登录和真实资料授权没有完成。现有 Academic Copilot 网站不需要停机或改域名。优先一位读者、一个宿主、两段明确许可的样本。此指南补足[身份提供商选择](mcp-issuer-choice.zh.md)之后的实际准备步骤；仅审阅数据，不创建租户、账号、注册、隧道或公开服务。

## 1. 按当前官方要求确认连接方式

| 宿主 | 第一轮如何选择 | 不应该做什么 |
|---|---|---|
| ChatGPT 的自定义远程连接 | 核对实际账户可以使用自定义 MCP 以及目标工作区许可。若所选授权方支持，优先使用其与宿主共同支持、经过审查的 CIMD 客户端方式。应在管理界面复制对应的确切回调和 client ID。新连接若采用 RFC 9207 issuer identification，官方说明允许稳定回调；否则需使用该连接的专属回调。CIMD 当前支持 public-client PKCE 或私钥签名的客户端断言，依实际授权方能力选择。 | 不把本机 URL/旧网站浏览器 session/我们自己的共享模型 key 当成远程 MCP 登录；不为满足示例直接改真实回调、打开匿名 DCR 或把身份信息从未认证的 header 当可信。 |
| Claude 的自定义远程连接 | 根据实际套餐核对自定义连接权限；远程 connector 是其云端调用服务，网址应标准 HTTPS 443。其 OAuth 可选已发布身份、动态注册或操作者预注册的客户端。预注册模式官方说明的回调为 `https://claude.ai/api/mcp/auth_callback`，仍应以实际界面和注册记录核对。 | 不把桌面 stdio 配置当远程地址，不从旧网站用 cookie 或自定义共享 API key 绕过每名读者及具体接收方的权限。 |

来源（2026-12-24 核对）：[OpenAI 官方插件认证](https://developers.openai.com/plugins/build/auth)、[Claude 官方 remote MCP 连接指南](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)、[MCP Authorization Server Discovery](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/authorization-server-discovery)、[官方 Python SDK OAuth](https://py.sdk.modelcontextprotocol.io/run/authorization/)。

特别说明：OpenAI 官方文档现说明其管理的传输层客户端证书也能帮助认证宿主；若将来采用这种方案，必须实际验证可信证书链和经过审核的 TLS 终止层如何向私有后端传递已验证身份。现网 Cloudflare 网页 Access、边缘签发的应用 JWT 和测试反代的假证书均不等于此验证。单凭 CIMD URL、client ID、IP 或有效 OAuth 登录，也不能替代独立的具体材料外传批准。

## 2. 用离线审阅器提前发现不一致

审阅器只读取显式选定的、有人工筛选过的公共字段 JSON。没有真实配置时也能看报告。

```powershell
python -I -B scripts/audit_mcp_remote_pilot.py
python -I -B scripts/audit_mcp_remote_pilot.py --public-projection evaluation/mcp_remote_pilot_audit/fictional-new-chatgpt.json
```

第二个文件是虚构演示；保留 `case_kind: fictional_fixture`，不能拿它登录。真正准备私测时，先选定实际身份方和入口，让操作者从官方公共 metadata/管理界面中仅复制示例所列的公共字段到一个**另存、不提交 Git**的文件，将类型写为 `operator_public_projection`。利用示例中的对象结构人工投影，而不是粘贴整个网络响应或其他设置导出。工具从不读取浏览器账户、token、授权码、私钥、用户 ID、client secret、PDF、数据库、网络或现网环境变量，也不打印输入值。不要把秘密放在任何允许的字符串字段里。实际资源未部署时保留缺口，别填假地址当真实。

具体检查：
- 入口与 `resource`、实际匿名 401 挑战中的 metadata URL、保护资源声明和单个明确 `issuer` 的一致性；
- 授权方公共 metadata 中授权码、PKCE S256、客户端认证能力、同一已审核地址的内省能力；
- 宿主实际注册模式、精确 client ID/回调和 CIMD 能力交集（新 ChatGPT 的稳定/专属回调模式分别检查）；
- 最小 `evidence:read`、具体接收方绑定 profile、第一轮两段约束。

这个范围**有意比所有合法 OAuth 部署窄**，仅为当前待集成的 recipient-bound RFC7662 候选。它要求标准端口、明确一个授权方、显式声明内省 Basic 能力和各 endpoint 同一审核 origin；某服务在 OAuth 标准下有效但未满足此候选，不能因此称它有漏洞或不支持 MCP。应选择兼容的官方提供商实际能力，或另行审查标准适配器，不伪造字段。CIMD 的公共 client 与动态注册并不自动证明收件宿主身份；由真实授权方和独立审核的接收方绑定核验身份。

返回 0/`static_profile_consistent_not_connected` 仅说明已给出的公共字段在该静态规则中相容。返回 1 是待解决不一致，2 是缺配置或无效输入。所有实际运行验收门槛始终显示 `not_verified`，无法用布尔值或伪造本地记录将其改成通过。不会打开连接或改变程序启动参数。

## 3. 安排下一次实际私测，不重新做已有合成实验

| 次序 | 实际必须取得的新证据 | 失败就怎样做 |
|---|---|---|
| A | 你选的真实宿主账号能添加此连接，实际授权方明确管理用 client 注册与资源受众，不需把模型 Key 给 E-CARGO。 | 仍使用本机试用，选择合适账号或身份方。 |
| B | 在独立测试域名/私有后台完成真实 HTTPS、受信 origin 及 OAuth discovery/PKCE，不能由旧网站登录代替；同一授权方返回可信访问令牌语义、读者、客户端、受众、过期和读权限。 | 不将候选暴露，优先修标准接口与身份校验，不能放宽受众或共享凭证。 |
| C | 明确选定材料版次和确切外传范围，数据库只读角色、recipient-bound 权限和实际受体审批一致；仍先用虚构样本，确认后另行批准两段真实摘录。 | 默认不给材料，不把原有 26 文献整体导入。 |
| D | 以真实宿主和实际批准的读者完成 search/fetch，核对原文的出版源、版次和范围。撤销授权后同一会话和新会话均无法再次获取。不影响另一个独立允许的测试读者。 | 保留实际错误和回滚，不能以 UI 能打开、HTTP 200 或 SDK 结构正确宣布已发布。 |
| E | 若 A–D 真实通过，再用[三条件对照记录器](../evaluation/mcp_host_pilot_recorder/README.md)按同模型、同资料、同问题、独立会话比较不提供资料、直接提供和调用 MCP。 | 证据不足、工具没被调用或无法观察均单独记录，不把缺失数据当成 0 正确或假通过。 |

新增[本机 managed issuer + recipient HTTPS 启动入口](mcp-managed-local-runtime.md)已在独立真实 Linux/PG/TLS 合成授权方的实际调用中通过。它只允许明确 opt-in 的 127.0.0.1，本机启动结合和撤权已测，不代表真实身份服务、商业宿主或远程可达。

已验证的 `candidate_runtime` 仍是回环临时签发者；[外部 canonical/私有入口](../evaluation/mcp_ingress_contract/README.md)与[内省 + 接收方 SQL](../evaluation/mcp_managed_issuer/RECIPIENT-JOIN.md)是分别验证的未整合生产候选。需要你醒后选定真实提供商和宿主才能按其能力实现及实际测试。合成测试中的 401、撤权和权利审查代码不会自动增加任何真实用户许可。
