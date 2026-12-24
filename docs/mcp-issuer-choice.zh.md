# 连接真实 AI：第一次私测怎样选身份服务

**此页是选择指南，不是生产配置。** 截至 2026-12-24，尚未接入真实商业 AI、用户的 OAuth 租户或公网域名；Research Copilot 原网站未变。如果只想今天看检索效果，优先用[本机只读试用](mcp-pilot-decision.zh.md)。它不需要新身份服务。网站让用户输入问题、AI 自己发起 MCP 请求，是两种不同的访问方式。

远端试用时，身份提供商负责确认**人是谁**，OAuth 授权服务器负责签发**允许哪个已注册客户端，为这名读者，访问哪项资源**的凭证。两者可以由同一服务提供。E-CARGO 才决定该读者是否能看这段原文，以及能否发给那个宿主。这两道许可缺一不可。用户不需要把自己的模型 API Key 交给 E-CARGO；若授权服务器需要资源服务凭据，应由部署者在服务器端保管。

| 备选路径 | 已从官方文档核实 | 首次试用前仍要证明 |
| --- | --- | --- |
| **沿用 Cloudflare，另开 Managed OAuth 测试应用** | [Managed OAuth 的签发和校验流程](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/managed-oauth/)与原网站的浏览器登录不同：AI 向边缘提交不透明访问令牌，受保护的源站收到 Cloudflare 签名的 Access JWT；刷新时重新评估策略。[应用 JWT 字段](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/application-token/)包含应用受众和读者标识。 | 源站必须验证断言，且必须从可信来源确定**最初获准的 AI 客户端**和权限范围。已查文档并未证明这些信息必然出现在转发断言中。应用受众不是 AI 客户端，服务令牌 ID 也不是用户授权的客户端。现有 Web Access 会话、隧道或未验证的头都不能替代。若无法可靠区分接收方，这条路径不能作为多宿主接入。 |
| **若已有 Auth0 租户** | [官方 Python MCP 快速入门](https://auth0.com/docs/quickstart/mcp/mcp-sdk-python)给出了资源参数与 API audience 的配置；[验证 API 访问令牌](https://auth0.com/docs/secure/tokens/access-tokens/validate-access-tokens)说明应检查受众和权限。它可提供标准授权流，但现有模拟令牌适配器不是通用 Auth0 接口。 | 确认准确资源 URL、测试账户、宿主回调和 client ID，再用真实颁发的令牌核对 issuer、audience、授权范围及读者/客户端映射。不要假定该租户提供当前内省适配器所要求的全部字段。[注销不等于让已签发 API JWT 立即失效](https://support.auth0.com/center/s/article/Invalidate-the-API-token-after-user-logout)；应分别测试 IdP 令牌生命周期和我们自己的即时撤权。 |
| **若学校或团队已运营 Keycloak** | [官方 MCP 授权支持矩阵](https://www.keycloak.org/securing-apps/mcp-authz-server)列出资源指示器、受众、注册方式和限制；此次查阅时，资源指示器和客户端元数据文档（CIMD）标为实验功能。[OIDC 端点](https://www.keycloak.org/securing-apps/oidc-layers)包括供受信客户端调用的令牌内省及撤销端点。 | 按实际版本确认资源参数生效、访问令牌具有正确受众；内省必须能区分两个已注册客户端及两名读者，旧令牌和本地资料撤权都按预期失效。不要全局开放动态客户端注册。若目前无人负责数据库、补丁和恢复，不建议为这次小试在内存紧张的 Windows 机器上新增一套。 |

**我会这样选：** 已有机构管理的合适授权服务，优先复用；否则可先查现有 Cloudflare 租户是否具备 Managed OAuth 以及可信客户端映射，不花钱新开服务，不改原站。选定一个宿主后，只登记它官方给出的回调与客户端方式，先用**虚构摘录**走全流程。看不到可信客户端身份、受众或只读范围时停止真实资料试用，不以共享管理员令牌兜底。

**验收一次即可先判可用性：** 在授权的账号中完成授权码 + PKCE 登录；实际宿主在同一对话调用 search 和 fetch；撤掉该读者或该接收方的摘录许可后，同一对话再次 fetch 应被拒绝，另一位仍有许可的读者不受影响。撤权不能追回以前已交付的内容。最后再测两个有出处的问题和一个证据不足的问题，不把协议连通当成回答正确。

宿主资格、管理员策略、回调、注册方式取决于实际账号，应以[OpenAI 主机端认证说明](https://developers.openai.com/plugins/build/auth)或[Claude 自定义连接说明](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities)为准。现阶段没有购买服务、创建租户、读取账户设置、注册真实客户端或切换域名。[当前受保护服务](../evaluation/mcp_managed_issuer/RECIPIENT-JOIN.md)只在隔离 PostgreSQL 与模拟身份服务下验证；本机经典 stdio 不适用于 ChatGPT 网页。
