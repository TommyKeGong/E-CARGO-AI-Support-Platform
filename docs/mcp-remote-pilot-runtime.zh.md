> 2026-12-30：独立分支已恢复原始运行时代码并完成新一轮合成数据的原生 SQL 与实际本地 TLS 验证，详见 [native report](../evaluation/mcp_remote_runtime/NATIVE_REQUALIFICATION_REPORT.md)。这仍是受保护的两条虚构证据试用候选，并非已部署或已接入 ChatGPT 网页。以下为原有阶段说明。

# MCP 远程试点源代码候选（接管后第一阶段）

**未部署。** 此独立入口将 OAuth 公开资源身份与实际 TLS 回环监听分离，不修改既有网站、数据库、stdio、本机 managed launcher 或已发布轮包。它不是身份供应商、Cloudflare 配置器或远程 ChatGPT 安装工具。先读[远程试点审阅](mcp-remote-pilot-audit.zh.md)与[本机 managed 入口](mcp-managed-local-runtime.md)。

## 设计及限制

- 显式 `--enable-remote-pilot` 才能使用新配置，默认不启动；要求 POSIX 私有目录和配置文件。Windows 本机路径不受影响，未来可选经授权的独立 Linux/WSL 主机。
- 规范资源必须为显式 `https://<DNS hostname>/mcp`；独立 issuer 与同源 RFC 7662 内省地址必须经操作者审核；实际服务仅监听 `127.0.0.1` 的独立 TLS 端口，禁用 proxy headers。网关须验证回环 TLS 证书并保留规范 Host；不根据 Forwarded 或 X-Forwarded-* 认定调用者身份。
- 只有 MCP、OAuth protected-resource metadata、受授权的单段 receipt 路由可以通过入口。管理、网站 API、健康详情和任意其他路径不通过；错误 Host、非 TLS、非回环 peer、错误 Origin 或重复 Authorization 拒绝。远程宿主若主动发送非规范 Origin，需要具体兼容性审计，不临时放宽。
- 只允许一个审核过的接收客户端、一个当前读者（允许空映射撤权）、两个固定版本 evidence ID。SQL 在个人、接收方、版权、片段 SHA、版次和时限检查基础上进一步求两个 ID 的交集，检索和 fetch 都受限。列入允许列表不是转移许可；还须数据库独立授权。新配置使用独立 remote-pilot DSN/内省环境变量及明确单独数据库/只读角色。
- 只读 `search` 和 `fetch`，BM25，不加载本地 LLM 或 encoder；现有并发准入、内省 TLS 验证、新鲜读者映射、SQL 受众绑定和 no-store 继续使用。缓存不能追回已经交付给宿主的文字。

## 配置示例（虚构标识，不可上线）

在独立的 owner-only POSIX 目录准备真实审核文件。示例中的域名及 ID 仅用来说明结构；真实试点先用虚构语料，并经用户批准、记录确切注册身份和 recipient。

```json
{
  "profile": "managed-issuer-remote-pilot-v1",
  "recipient_profile": "recipient-bound-v1",
  "retrieval_mode": "bm25",
  "resource": "https://mcp.example.invalid/mcp",
  "listen_port": 28769,
  "issuer": "https://issuer.example.invalid/academic",
  "introspection_endpoint": "https://issuer.example.invalid/introspect",
  "introspection_client_id": "fictional-resource-verifier",
  "clients": ["fictional-receiving-client"],
  "reader_map": "readers.json",
  "issuer_ca": "issuer-ca.pem",
  "server_certificate": "server.pem",
  "server_private_key": "server-key.pem",
  "db_role": "mcp_managed_reader_remote_fixture",
  "db_name": "mcp_managed_pilot_remote_fixture",
  "approved_item_ids": [
    "ev1_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "ev1_bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
  ]
}
```

`readers.json` 与本地 managed 入口结构相同，但最多一个映射。独立的私有进程环境使用 `ECARGO_MCP_REMOTE_PILOT_DATABASE_URL` 和 `ECARGO_MCP_REMOTE_PILOT_INTROSPECTION_SECRET`；不要沿用旧数据库环境或在 Git 中存放真实值。服务的 TLS 证书供本地网关验证（必须有正确 SAN）；发行方 CA 单独信任。配置验证只检查文件、TLS 配置及映射，不探测网络或登录：

```sh
PYTHONPATH=backend python -m app.evidence.remote_pilot_runtime \
  --enable-remote-pilot --config /private/pilot.json --validate-config-only
```

仅在真实发行方、专用数据库和许可完成后，才可移除 `--validate-config-only` 在私有主机启动。外部网关配置仍须单独验收，不使用 `noTLSVerify` 或开放 8000/5432/11434，也不修改现有网站域名。网关错误转发不能替代 OAuth 身份校验。撤销 reader map 或数据库权限后应重新认证并拒绝；停独立入口/网关可回滚。

## 目前验收与下一步

[本轮验证](../evaluation/mcp_remote_runtime/README.md)用真实 SDK 2.4.1、实际回环 TLS、模拟内省、虚构证据和 SQL 编译检查验证了候选边界。**尚未**验证真实 issuer token 语义、实际 PostgreSQL 两条 allowlist 查询、真实域名网关、ChatGPT 注册及其授权后调用。不要将本轮测试称为网页接入成功或回答质量改进。

下一步：指定独立测试主机及 HTTPS 域名，核对真实 ChatGPT 账号的自定义 MCP 入口和准确回调；确认 issuer 能用预注册客户端或受审 CIMD 实现 exact audience、subject、client、scope、expiry、access token 类型及撤权；用独立 PostgreSQL 建立两段虚构资料，然后验证真实网关和用户 OAuth→search→fetch→撤权。批准真实资料外发之前不导入受限制文献。
