# 下一步：真实 MCP 连接只差哪些决定？

截至 2026-12-30，独立的 MCP 远程候选代码已打包，在 Linux 上实际完成
PostgreSQL、TLS、官方 MCP SDK、OAuth discovery、授权码 + PKCE、
search/fetch、引用与撤销的完整虚构资料测试。已有本机 Codex 自有 AI
试用也独立通过；这不等于 ChatGPT 网页已经连接。旧 Research Copilot
网站无需修改。

## 先确认这三项，不用购买 API Key

| 决定 | 建议 | 目前状态 |
| --- | --- | --- |
| 用哪个真实 AI 宿主及账号/工作区 | 首选用户想使用的 ChatGPT 网页账号；先只查看 Plugins 中是否出现 Add custom MCP server，能否创建，不提交注册。若账户没有此功能，可继续使用已验证的本机 Codex；不为一项尚未可验证的功能付费升级。 | 实际账户权限未核对。 |
| 用哪个真正的授权方 | 优先已有的、可管理且能展示真实 OAuth discovery、S256、实际客户端/回调、资源受众、最小权限、可信相关内省字段（RFC7662）的提供商。现有 Cloudflare 网页 Access 登录并不等于 MCP OAuth；不要默认复用原站凭据或放松受众校验。 | 未选择实际 issuer/client。 |
| 测试域名与私有 HTTPS 入口 | 如仍选择 mcp.kegong.dev，需独立解析、受信 HTTPS 及只转发到独立私有 TLS listener，保留 canonical Host；不影响 ecargoragdev.kegong.dev。若选择其他域名，要单独审核。 | 此前 DNS 检查未解析；未创建新入口，未配置 Cloudflare。 |

参考当前已查官方资料：
[OpenAI 自定义 MCP](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)、
[OpenAI MCP 认证](https://developers.openai.com/plugins/build/auth)、
[MCP 授权服务发现](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/authorization-server-discovery)。
真实入口权利取决于实际账号及工作区，不能从文档笼统承诺 Plus
账号一定可用。用户自己的 AI 负责回答，E-CARGO 只负责检索，因而
不需要向 E-CARGO 提供模型 API Key；AI 宿主本身的权限和费用是另一个问题。

## 决定后由开发人员完成

1. 从真实宿主复制其精确回调及客户端注册方式，确认实际 issuer 的
   discovery、OAuth code+PKCE、受众、scope、客户端身份和即时撤权能力，
   不把模拟测试的固定 public client 当作实际宿主。
2. 使用 [MRRemote1 人工安装包](../packaging/mcp_server/MRRemotePilotWheel1.md)，
   独立只读数据库及两条已审查虚构记录。配置受体绑定、内省客户端凭据、
   私有 TLS 证书；真实客户端 ID、秘密、私钥和数据库凭据仅在受保护的
   管理配置中保留，不提交 Git。
3. 对审批的专用远程地址使用既有
   [匿名发现预检](mcp-remote-operator-readiness.md)，它只检查 canonical
   401、protected-resource metadata、issuer metadata；不发送 token/
   credentials，也不证明真实登录成功。实际注册模式可能为 provided、
   CIMD 或 DCR，取决于真实宿主与 IdP。此次新集成只验证预注册 public
   client，未验证真实 CIMD/DCR。
4. 通过实际宿主完成一次虚构资料 OAuth 登录、search/fetch、引用与撤权；
   不把界面可打开或合成 SDK 测试当作真实接入证明。之后才单独核对真实
   资料的出版版次、摘录范围、外传许可和接收者授权。

用户当前仅批准受保护的虚构远程测试。尚未批准具体真实资料外传，
也没有现成公共连接 URL。下一次应优先获得真实宿主/issuer/域名三项
选择，而非继续重复模拟实验。
