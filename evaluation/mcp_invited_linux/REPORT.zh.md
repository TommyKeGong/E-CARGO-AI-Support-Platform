# E-CARGO MCP 第九阶段：未来Linux/AWS无Docker部署准备
没有创建或修改AWS、Windows、现有网站、Cloudflare或实际邀请数据。

建议未来先用单一轻量Linux x86_64 CPython3.12服务实例，MCP只检索授权证据，
不运行Qwen或其他生成模型；生成仍由用户自己的AI宿主完成。部署角色分离：
用户AI host负责对话、模型推理和引用，Cloudflare Access是身份issuer，
cloudflared为单独入口进程/账号，仅连接loopback HTTPS并验证证书，
MCP低权限服务账号只读程序、仅能写私有状态，独立operator做版次/许可/逐用户授权。
明确元数据-only发布零正文/零scope；正文候选需单独许可与scope，登录不等于授权。

新增Linux离线preflight：核对真实已批准配置/目录/证据哈希、28个已安装精确
runtime版本、独立resource/issuer、SQLite只读状态完整和authority、TLS密钥/签发链/
SAN/到期、停用的127.0.0.1端口。仅本地检查，不请求网络、不读取任何实际用户名/
论文库或新增权限。metadata-only与证据模式严格区分。给未来systemd环境生成
默认立即Admission或者明确有界队列opt-in的低权限draft，含只读ExecStartPre；
安装/启动服务是后续独立批准行为。未来AWS需单独预算及授权、不得推断免费，
也不能自动搬历史真实身份、原库、论文或复制活跃邀请状态。

两次独立实际测试回执完全一致：每次13 preflight CLI（11拒绝控制），
5 renderer CLI（3拒绝控制），2份真实systemd-analyze静态verify通过，
只手动执行2条ExecStartPre只读命令。模拟metadata-only为0段、D为317；
原模拟状态DB哈希不变。错模式/配置/证据/目录/版本锁/CA/SAN/活动监听/
数据库authority全部拒绝；不合格的root账户、嵌套状态路径、覆盖已有unit拒绝。
未实际systemd安装或执行service，也未验证真实DNS、issuer、用户宿主或AWS。
