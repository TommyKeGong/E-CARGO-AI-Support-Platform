# 2026-12-30 E-CARGO MCP 通宵开发交付汇报

## 一句话结论

**MCP 的本机自有 AI 连接、隔离远程协议候选、可审查的资料管理、评估计划和网站接入指引已经实现并测试；绝不是已经发布到线上。** 当前主要障碍是实际宿主账号是否支持、真实 OAuth 授权与独立 HTTPS 入口，以及 E-CARGO 基础理论资料的确切版次和外发权限。

原 Research Copilot、Solution Advisor、数据库、原 Qwen 启动器均未改部署。
今晚没有启动本机 Qwen 或 Docker，没有真实文献外发；仅 M7 使用既有已登录 Codex
账号实际调用自己的模型一次，内容全部为明确批准的生成虚构资料。
早先真实本机 Qwen 两段局部资料测试（两项正例、一项不足对照）是历史结果，
本晚未重新执行。以下逐里程碑列出的测试数是各自观察，不相加冒充独立样本。

## 1. GitHub 分支：三份独立成果

| 分支/候选 | 实际 SHA | 用途 |
|---|---|---|
| [原 MCP 功能分支](https://github.com/TommyKeGong/E-CARGO-AI-Support-Platform/tree/feature/mcp-server) | b01991bf9cc605e559b7c139715a72633c1fdc4d | 未变 |
| [夜间本机/资料/界面开发](https://github.com/TommyKeGong/E-CARGO-AI-Support-Platform/tree/work/mcp-offline-qa-hardening-20261230) | f4746cc4bab9375dfcd5f3f46a730049b7690c52 | 本机、评估、接入指引 |
| [独立远程复核](https://github.com/TommyKeGong/E-CARGO-AI-Support-Platform/tree/work/mcp-remote-reconciled-20261230) | cfe23c999247b15273a359b82c8270c36cd055d3 | 已验证的独立远程候选 |
| [合并复核候选](https://github.com/TommyKeGong/E-CARGO-AI-Support-Platform/tree/review/mcp-integrated-candidate-20261230) | 合并源码 49174596906082dd3203603ca42187d09c0c7524 | 两套功能同一源代码候选，非发布 |

合并基点 55166554be3ca80e11685060decc4e2fdb369235，只有 PROJECT_STATE.md
两边新增段落冲突：保存双方各三项新增记录的原字节，基础部分只保留一份。
其余 25 个本机侧、41 个远程侧改动文件与各自父提交精确相同。
主分支 aae3030f828f1f55ce241e1a856ca1a328ec6c95 不变；不合并主分支、不部署。
源码候选与以下固定发布物并非同一个版本，不能用最新分支 SHA 冒充安装包 SHA。

## 2. 今晚开发了什么

| 里程碑 | 实际工作与关键结果 | 界限 |
|---|---|---|
| M1 | 从 NewMCP da5afc9 接续，校验输入角色、分隔符、模型 JSON 及当轮工具 ID；15/15 控制器测试 | mock，无新 Qwen |
| M2 | 可审查多资料 manifest，明确本地显示范围、版次/页/区间/哈希、动态 grant/revoke；新增 11 项，真实 SDK 虚构三资料 12 calls | 未扩展实际两段许可 |
| M3 | 本地 operator inspect/plan/apply/withdraw，明确摘要审批与原子 grant 更新；40/40 回归，34 CLI | 不向普通宿主开放写工具 |
| M4 | 生成初始空 grant 的虚构 starter；真实 CLI 搜索/获取/撤回，45/45，47 CLI / 15 SDK | 零真实文献 |
| M5 | QA controller 接入待审核资料，生成前后重新核验取证；新 11/11，88 实际 SDK / 50 scripted generation calls | 合成模型，无自然语言准确率 |
| M6 | 实际 loopback HTTP provider 传输及超时、取消、错误/截断控制，6 项，22 HTTP 请求 | 备用测试，不运行 Qwen |
| M7 | 用户自有 AI：真实已登录 Windows Codex CLI 0.166.0，3 虚构来源、7 MCP tools，精确搜索/获取/页码，NO_MATCH | 真实模型与实际宿主使用一次，非学术评估 |
| M8 | 新便携 ZIP、手工 config、明确权限、5 个完整性反例，24 CLI / 32 SDK | 冻结便携源码，不自动注册 |
| M9 | 远程资格/认证准备，匿名 discovery 预检；19 虚构探测情形、34 实际 loopback HTTPS | 未创建/探测真实远端服务 |
| M10 | 10 DOI 书目版权筛查，5 可进一步审查、5 HOLD | 元数据不是资料许可 |
| M11 | Windows 30 个精确哈希依赖轮子，干净 Python3.12 venv 离线安装、pip check；重测固定便携包 24 CLI/32 SDK | 无全局 Python 改动 |
| M12 | 30/100/500 合成摘录，60 对检索/获取结果一致；500 条 broad query median 318.09→95.65 ms，缓存仍实时重验权限与源文件 | 合成负载，不推到真实全集 |
| M13 | 本地 manifest→独立 SQL 交接，实际 PG16.16+vector0.8.7；19 checks/5 CLI/16 SDK | 两侧权限独立；不等价 ID，不自动外发 |
| M14 | 原 20 资料上限核对，26 资料两独立数据库可分别服务；23 checks/12 CLI/139 SDK 单次最终 | 非统一检索 |
| M15 | 新显式可选 32 资料上限，默认20不变；单一 SQL 26 合成来源，37 checks/19 CLI/114 SDK | 未修改生产/真实资料上限 |
| M16 | 安全离线环境、核心/本地累计回归及旧 artifact 审核，305 pass/1 skip/130 subtests | 合成测试，非实际用户答案 |
| M17 | 恢复旧远程提交 38e422a，独立 requalification：实际 PG+TLS/SDK 84 checks/38 SDK/20 receipts | 历史后续 5 文件未找回，新 harness 独立复核 |
| M18 | 安装包 MRRemote1 与手工 kit，固定源、隔离依赖、实际安装后 PG/TLS/SDK 84 checks，旧 managed-local 实际 17 checks/20 SDK | 没有对外注册或发布 |
| M19 | 真正官方 SDK 客户端 OAuth discovery/code+PKCE/refresh/revoke，安装版、PG/TLS；19 checks，8 SDK/6 receipts/24 introspection | 模拟发行者，不是真实 ChatGPT 网页 |
| M20 | 27 DOI 元数据，25 个作品/家族（7基础、11方法、7应用），新增18；6应用可审查，19 HOLD | 全部基础/方法尚未有可外发的确切许可 |
| M21 | 同模型三臂测评记录器；12 英语非公式拟题、36 NOT_RUN，23/23 Linux 与 Windows | 真实学术正确率 null |
| M22 | 静态 Connect your AI，53 前端测试及5个 build 变体；正常/Cloudflare 不含新预览 | 云浏览器缺失、官方403、原生浏览器因资源未启动，视觉验收待完成 |
| M23 | 独立合并源码复核并再跑实际 native/SDK 和累计离线测试 | 并非生产发布，见下一节 |

当前合并[总体验收摘要](../evaluation/mcp_integrated_candidate/integration-observed.json)、
[累计离线原始摘要](../evaluation/mcp_integrated_candidate/offline-regression-observed.json)、
[实际源码 native](../evaluation/mcp_integrated_candidate/native-source-observed.json)、
[安装版 OAuth](../evaluation/mcp_integrated_candidate/installed-oauth-observed.json)与
[固定便携 ZIP 复验](../evaluation/mcp_integrated_candidate/portable-archive-observed.json)均可独立查阅。

所有源代码及详细历史记录位于 [PROJECT_STATE.md](../PROJECT_STATE.md)；
M7 真实宿主与其他合成模型严格区分。旧网站运行资料与新 MCP 证据授权体系分开；
服务器不需要调用本机 Qwen 或用户输入模型 API Key，但宿主自身权限/额度适用。

## 3. M23 合并后真正验收

以下数字来自当前合并源码 4917459 的重新运行，独立记录，不与上表累加。

- 核心与累计离线 suite：13 组 **305 pass / 1 skip / 130 subtests**，包括核心124、
  evaluation 80（1 skip）、本机101；2 个可选 pytest 配置警告。一遍实际运行与 M16
  receipt 同字节。包含使用已安装固定历史本地 core wheel 的官方 SDK 子进程（非新安装包）。
  旧 Windows 便携 ZIP 本轮核对实际 94,740 B 与 SHA 后在既有准确安装的 Python 环境重跑；
  24 CLI、32 SDK、5 negative integrity controls，初始空 grant、三源获取、未命中、
  两种协议（2025-11-25/2026-07-28）和撤回均通过。是旧包实际复验，不是合并源码重建。
  不使用 Qwen/真实文献。
- 专门远程源码测试 7 pass +20 subtests；三臂科研记录器 23/23。
- 真实合并**源码** remote runtime 在独立 native PostgreSQL16.16 / pgvector0.8.7、
  loopback TLS 及官方 SDK 2.4.1：84 named checks、38 SDK、20 receipt、
  15 raw controls、69 真正 TLS introspection POST；两条 allowlist 对照三条普通
  recipient-approved 合成记录，第三条无法读取；数据库只读/旧 token/许可撤回/
  版本不匹配拒绝；临时资源全部关闭。
- 冻结的**安装版** c1ad0f9 wheel 已安装在前次验证环境，未重新打包或安装为新候选。
  用新接口合集的 actual OAuth 客户端 harness 再测：19 checks、3×401 invalid
  claim controls、8 SDK、6 receipt、6 token 请求、1 code exchange/1 refresh/1 revoke、
  24 introspection，输出与 M19 完全同字节。19 个 source preimage 和 wheel
  内文件逐项 SHA 对应合并源码，全匹配；安装版并非合并 SHA 标记的新品。
- 前端隔离复用已审锁缓存，ESLint、53/53 tests、明确 MCP preview 构建、
  默认构建+误置 flag、Cloudflare Advisor 与 MCP 双 flag 构建均通过。
  preview 出现 onboarding chunk，默认与 Cloudflare 不出现；旧 Advisor chunks 保留。
  没有真实 UI 视觉验收或网站测试，原浏览器不受影响。
- 远程与本地变动代码 lint 和 diff whitespace 检查通过；未执行全历史安全审计。
  所有实际网络 fixture 只在云端临时 loopback，模型/真实外部服务调用为零。
  Windows 本轮仅执行 Git 同步、固定便携 ZIP 的低资源独立虚构 SDK 复验及报告保存，不运行任何模型或浏览器。

## 4. 安装产物：保持原始版本，避免假装新版本已部署

这些是独立制品，不是公开下载服务。GitHub 只发布公共安全源码/说明/摘要；
具体已知产物在用户批准的结果目录或原试用 workspace 中。不要把真实资料夹在 ZIP。

| 产物 | 冻结 source/version | 字节或配置摘要 SHA-256 | 验证和限制 |
|---|---|---|---|
| 便携 fictional host ZIP 94,740 B，`ecargo-reviewed-fictional-host-v1-9bfbc34f28c8.zip` | 9bfbc34f28c87486fe3583448a329748d9af76f5 | dfe2b7cab1bd56ec720b6a2f760ca2158d85c355b0ba9bed245ad0362248487a | M8 双构建一致，M11 干净 Windows venv 真正试用；M23 核对原 ZIP bytes 并同一受控测试再通过，未重建/不称最新代码。 |
| 便携内 core wheel | d2b119bb1884370b2359f0b859f37ff9f139ad2b | dd54b84586a0339809e411a28b7b6e9aa3f90e311e1753e1bd87679c44f4e06e | 便携 Windows 原件；本次 Linux 测试的同源码重建 wheel 哈希 f2565fad05b74f86754dea55845992d6f56f3f11d7c3b4ceb00dce46600b6a36，不是同一 wheel bytes |
| Windows 30 公共依赖 wheel manifest | CPython3.12.16 amd64 | 9386e2a48a99d1501903424345e8bfa4116f155e0b64a439e033550e1b73f955 | M11 精确哈希离线验证；不默认支持新平台 |
| 原始 remote Git bundle 15,309 B | 38e422a9789318849b1a5ab6f29403e8f061042b | 98a2394a82c7419c5e354e2da1fb7e63d391d12cbc6687c642e7e724522aba91 | M16/17 已校验旧实际 bundle，后来 5 文件未恢复 |
| MRRemote1 remote wheel 66,873 B | c1ad0f9de02600f6d5301e9b0e7fbc70e6fd3a7f | bfd0d4fc361a9f7284e00e1caa2c86b61f388aa193d508cc3bb55c5fe4e3ea78 | 本轮重新核对 wheel bytes、源码19文件和已安装 OAuth 测试；Linux，虚构资料 |
| MRRemote1 operator kit 77,147 B | c1ad0f9de02600f6d5301e9b0e7fbc70e6fd3a7f | 11d9932145f4405ab491a55244cf71fc6f98b85f9e6cbf3037b7305cea835aaf | 本轮重算 SHA，未创建公共域名/真实配置 |

## 5. 你现在可以先做什么

**本机试用最实际，不需要启动 Docker、Qwen 或另购模型 API key。**
使用已核验的旧便携 ZIP，从专用 Python 3.12 环境进入，严格按
[便携安装](mcp-reviewed-fictional-host.md#portable-reviewed-owner-bundle-december-30)
与[Windows 精确离线依赖](../evaluation/mcp_local_paper_manual/OFFLINE_WINDOWS_SETUP.md)。
先核对 ZIP/manifest，create 生成虚构 PDF 和空 grant，inspect，plan，apply；
生成本机宿主配置供手工审查，不修改全局设置。使用已登录 Codex 时，试问三个
**虚构** DOI，各 search 后 fetch，再测试一个未知 DOI 和撤回后的原 ID。
这是已有真实宿主证明的路径，不会为真实 paper 自动外发许可。
真实书目或局部纸本/本机源，需要独立资料批准和正确的作用域。

## 6. 网页使用与远程仍差什么

[当前网站接入指引候选](mcp-onboarding-preview.md)仅供显式预览，未发布到
ecargoragdev.kegong.dev。普通网页不能使用本机 Codex 的 stdio 配置。
[实际连接决策清单](mcp-actual-connection-checklist.zh.md)只需先确定：

1. 哪个真实 AI 宿主和实际账户有创建/连接 custom MCP 功能；不要从 Plus 会员
   自动推断支持。
2. 选择真正 OAuth issuer/客户端注册方式。合并候选已验证固定公共客户端的
   authorization code + PKCE，没验证真实商业宿主、DCR 或 CIMD；旧网 Access 登录
   不能直接当 MCP OAuth。
3. 选择独立 HTTPS 测试域与受保护入口，确实可达且证书、canonical resource、
   受众、内省与权限有效；此前拟议域名 DNS 未解析，现有网页不需变更。
   仅当这三项明确后启动虚构二资料远程连接，实际由该宿主完成 login/search/fetch/
   revoke。不得把健康检查或 mock SDK 测试称为网页接入。

最后才由权利方/操作者核对真实资料：M20 25 源候选中6项可进一步审查、19 HOLD，
理论和方法文献 18 项均未确认具体可外发的版次/段落许可。优先独立撰写并经教授核准的
基础术语表，用 [M21 三臂评估](../evaluation/mcp_host_pilot_recorder/EDUCATIONAL_EVALUATION.zh.md)
独立评估闭卷、直接核实证据、MCP 检索三者真实问答，且明确错误引用和没证据时的回答。

**建议**：先让用户确认上述真实宿主资格/授权方/域名，再安排不重复的实测；
同时让教授审基础术语与 GRA/GMRA 对照资料。没有新证据之前，我们不称 MCP
优于 GPT，也不因 UI 可用而宣称学术准确率或网站已经升级。
