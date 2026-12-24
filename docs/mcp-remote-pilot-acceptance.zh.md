# E-CARGO 首轮远程 MCP 验收

先恢复并审查远程候选提交和后续五个文件。第一次远程验收使用两个获准的虚构证据、一个同样拥有数据库读权限与接收方权限但不在试点白名单内的虚构证据，以及两名独立测试读者。只使用单独的测试库和测试配置。

## 部署前填写的配置

| 责任方 | 需提供或确认 |
| --- | --- |
| 机构或项目授权服务 | 测试租户与确切 HTTPS issuer。验证公共发现文档、授权码流程、PKCE S256、授权与换码时的 `resource` 绑定、选定的客户端注册方式、准确的回调 allowlist。由授权服务确认内省端点与资源服务的认证方式，并以两名虚构用户的测试访问令牌核对 active、issuer、subject、客户端、精确 audience、scope 和 expiry。凭据通过部署者管理的密钥存储注入。 |
| MCP 运营者 | 唯一外部资源，例如 `https://mcp.example.invalid/mcp`。配置独立的本机 TLS 监听、服务账号、新数据库、非所有者只读角色和恰好两个许可 ID。按已验证的发行方、用户与已登记客户端建立读者映射，再分别配置个人和接收方授权。核对健康检查及撤权人员。 |
| HTTPS 网关运营者 | 经批准的独立测试主机名或可用的 OpenAI Secure MCP Tunnel。公布地址后以实际连接产生的资源标识核对 OAuth 发现和 audience。只路由配置声明的 MCP、资源发现和受保护 receipt 路径。保留必要的协议头、状态码和 `WWW-Authenticate`，阻止缓存和敏感内容日志，清除外部传入的转发或身份断言头。配置经审查的网关到源站信任及回滚，核对源站无外部监听。 |
| ChatGPT 工作区管理员或有权测试者 | 在目标工作区确认创建自定义 MCP 的权限。当前界面从 Plugins 添加自定义 MCP server，旧界面从 Apps 创建草稿。选择 OAuth，从实际连接管理页面复制精确 client ID、注册方式和回调。若实际 issuer 满足 RFC 9207 条件，新连接可使用稳定回调 `https://chatgpt.com/connector_platform_oauth_redirect`。需要专属回调时使用界面提供的 `https://chatgpt.com/connector/oauth/{callback_id}`。首轮保持草稿或最小测试范围。 |

优先核实已有机构授权服务是否能产生远程候选要求的内省结果。Cloudflare Tunnel 可作为 HTTPS 网关候选。若采用独立测试路由，配置评审至少核对以下三个值，源站证书由私有 CA 签发时另配 `caPool`。

```yaml
# 仅供校对源站参数，地址和端口均为占位值
service: https://127.0.0.1:8766
originRequest:
  originServerName: mcp.example.invalid
  httpHostHeader: mcp.example.invalid
  noTLSVerify: false
```

现有 Cloudflare 网页登录只能说明浏览器访问策略。若另评估 Cloudflare Managed OAuth，须以测试租户实测是否可以从可信边界取得当前候选所需的客户端、读者、受众和 scope。官方文档所述的源站 Access JWT 路径需要独立核对，现有 RFC 7662 验证器能否直接使用仍未确认。先用[离线审阅器](mcp-remote-pilot-audit.zh.md)核对选定部署的公共字段，再用真实测试链路验收。

参考 [OpenAI 工作区配置](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)、[OpenAI OAuth 认证](https://developers.openai.com/plugins/build/auth)、[MCP 授权发现](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/authorization-server-discovery)、[Cloudflare 源站参数](https://developers.cloudflare.com/tunnel/reference/origin-parameters/)及 [Cloudflare Managed OAuth](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/managed-oauth/)。

## 逐步验收并保留脱敏记录

1. 从实际宿主或等价外部测试客户端确认 TLS 和匿名 MCP 响应。记录 401 challenge、资源发现 200、外部资源与 issuer 一致、只读 scope。确认缺少许可的浏览器和直接访问也无法取得 receipt。仅记录状态、断言和阶段。
2. 以测试读者 A 真实登录并授权。确认 S256、精确回调及资源绑定，并用受控记录核对令牌类型、内省字段及每请求读者映射，登记测试账号的脱敏代号。检查宿主发现的业务工具只有只读的 `search` 和 `fetch`。
3. 让 A 搜索并 fetch 两个获准 ID。用同一授权上下文验证 receipt 的版次、范围、页码、摘要与来源一致。用有普通读权限的第三个 ID 做白名单反例，分别验证搜索无泄漏、直接 fetch 和 receipt 拒绝，并与未知 ID 对比。让独立读者 B 完成自己的授权与允许读操作。
4. 在同一会话依次测试撤掉 A 的个人许可、接收方许可、映射和 IdP 访问令牌。每种变更前恢复相应基线并确认可读。每次撤权后测试真正发出的下一次 search、fetch 和 receipt 请求，并用新会话复验。记录预期与实际、撤权起始与首次拒绝时间，确认 B 的独立许可仍有效。宿主复述历史对话中的文本无法证明服务仍交付资料，已交付内容也无法通过撤权追回。仅当宿主拒绝重复调用时，以同一测试身份的受控客户端补测服务端，并记宿主结果为未观察。
5. 分别记录授权服务、网关、真实宿主和数据库组合的版本、结论及证据。出现错误时撤销试点资源授权并按已审批的试点路由回滚。验证期间发现私密数据或无法确认客户端身份时停止。全程使用独立测试设施，保留的记录只包含必要的脱敏元数据。

## 单独评估回答质量

OAuth 和撤权验收完成后，使用[三条件记录器](../evaluation/mcp_host_pilot_recorder/README.md)预登记问题、判分规则和精确证据版次。固定同一宿主与模型、问题、指令、输出预算，使用独立新会话并平衡顺序。三个条件为不提供材料、直接提供获准摘录、通过 MCP 获取同一获准材料池。后两者固定可用材料预算，分别记录真正交付的资料及宿主实际工具调用。加入证据不足的题目，由盲评独立判断回答正确性、覆盖、恰当弃答、引用位置和引用对主张的语义支持，报告配对样本数、失败和不可观察结果。首轮合成协议通过只回答连通、权限和交付问题。
