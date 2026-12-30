# M24 E-CARGO MCP 依赖与供应链风险审查（2026-12-30）

## 结论

这是一轮**实际公共软件包漏洞数据库与依赖完整性核查**，不是安全认证，也不是线上
漏洞利用验证。原完整复核分支 d9bebd8、两个历史 Python wheel/便携安装包、
Research Copilot 网站均不改。单独 security review 候选只更新一个前端 dev 锁条目。

- **首要运行风险：pypdf 6.21.4，HIGH 8.7，CVE-2026-150312。**
  Python 两个数据库都命中。它是 Windows 本机 PDF 路径的实际运行依赖，
  也是 Linux 本机 PDF 测试环境的依赖；不在冻结的 Linux 远程 MCP 运行锁中。
  暂缓引入任何未知来源 PDF，直到独立解析器主版本兼容验证完成。
- npm 批量接口匹配 6 条通知、3 个唯一被影响版本，均标为开发依赖。
  其中兼容范围内的 cross-spawn 已在独立候选从 7.0.6 更新到 7.1.2，
  官方 advisory 复查不再匹配它的 3 条通知；旧分支/旧网站仍未更新。
- 另有 ws 8.21.0 HIGH、minimatch 9.0.9 两条 MODERATE，父工具分别
  固定版本/限制 major，不盲目 override。两项更新应单独验证其上游工具链。

## 1. 具体核查范围、数据来源

- Windows portable [冻结 30 wheel](../mcp_local_paper_manual/portable-wheelhouse-win-amd64.json)；
  Linux remote [冻结 32 wheel](../../packaging/mcp_server/remote-linux-py312-wheel-inventory.json)。
  去重 34 个 Python 包版本，对每项查询
  [PyPI JSON 精确版本接口](https://docs.pypi.org/api/json/) 与独立
  [OSV querybatch](https://google.github.io/osv.dev/post-v1-querybatch/)；
  34/34 返回、OSV 无未处理分页。62 个平台分发项与各自冻结 filename/SHA-256/size
  全部匹配，未标记 yanked；32 个现有 Linux remote 第三方 wheel 内容实际重算哈希匹配。
  Windows wheel 的原实际哈希已于 M11 和固定 M23 安装包复验确认；本轮再次核对注册
  元数据而未重跑 Windows 安装。对照的两个漏洞源都只匹配 pypdf 该通知。
  没有匹配已知通知 ≠ 无漏洞，数据库会变动。
- 前端 d9bebd8 [完整锁](https://github.com/TommyKeGong/E-CARGO-AI-Support-Platform/blob/d9bebd821c221918e90d8e878b2edc152df56b2c/frontend/package-lock.json) 418 非根记录，
  377 公共包名称/413 唯一名称+版本，按公开
  [npm bulk advisory API](https://docs.npmjs.com/cli/audit.html/) 提交。
  只发送这些公开名称和版本数组、不发送私有文件、项目树、源代码、密钥或用户
  环境。所有记录的 registry URL 与 integrity 类型先做约束；旧 M23 313 个
  Linux 实际安装包的 package.json version/name 与锁一致，105 个可选/平台相关等
  未在该环境安装，不当成当前运行组件。系统浏览器、Node/npm、Python 解释器、
  PG/vector 原生库、已有 Docker 网页镜像、M16 专用 pytest/Ruff 等测试工具、
  虚构 PDF/真实原文和项目自身源码漏洞没有统一扫描。
- [依赖 inventory CSV](sbom-inventory.csv) 480 个第三方分发/锁条目，不含根工程；
  平台/可选/development 标记分开，实际 license/notice 文件名、版本及摘要来源分开，
  不把重复 wheel 或可选分发当成不同受影响包。npm 418 条中 298 dev（含59 optional）、
  120 non-dev（含53 optional）；锁中 non-dev 不等于浏览器运行代码，Vite 等也可能
  为 build 工具。旧网站运行环境未读取，本报告不宣称它是否存在同样漏洞。
- [PyPI返回摘要](pypi-observed.json)、[OSV摘要](osv-pypi-observed.json)、
  [npm批量摘要](npm-bulk-observed.json)、[固定版本元数据](remedy-metadata.json)、
  [总摘要](audit-observed.json)。实际官方 API 均可用，不用错误/超时冒充无结果。

## 2. 风险、修复与实际可达性（不包含利用方式）

| 优先 | 实际包及影响范围 | 官方修复 | 对本工程的判断 |
|---|---|---|---|
| P0 本机 PDF 上线前 | pypdf 6.21.4；[GHSA-vxwm-8m4v-3m2w](https://github.com/advisories/GHSA-vxwm-8m4v-3m2w) / CVE-2026-150312 HIGH 8.7 | 7.2.0 | reviewed_manifest.py 使用 PdfReader、extract_text 等实际路径；特定 PDF CMap 可能造成内存耗尽。SHA/页数/现有授权不能证明内容无恶意。本机受控生成测试没有复现恶意内容；远程 Linux runtime 锁不含 pypdf。 |
| P1 构建机 Windows | cross-spawn 7.0.6；[GHSA-ghv9-86vm-4v8m](https://github.com/advisories/GHSA-ghv9-86vm-4v8m) Critical，[GHSA-m6qr-m48x-3xhh](https://github.com/advisories/GHSA-m6qr-m48x-3xhh) High，[GHSA-w3gc-668g-rf8f](https://github.com/advisories/GHSA-w3gc-668g-rf8f) High | 7.1.0、7.1.0、7.1.1；候选 7.1.2 | eslint 8.57.1 依赖 ^7.0.2。Windows 非可信参数/批处理命令特定条件下触发，当前项目的 lint/build 固定命令，不证明应用实际可利用；开发机风险仍应修。 |
| P1 开发服务器/工具 | ws 8.21.0；[GHSA-37g9-w4hg-h9qr](https://github.com/advisories/GHSA-37g9-w4hg-h9qr) HIGH 7.5 | 8.23.0 | Miniflare 5.20261129.0-beta 精确 pin ws 8.21.0，Wrangler 4.170.0 精确 pin 该 Miniflare。局部工具 WebSocket 可能受不可信 peer 引起的资源耗尽；不是证实部署 Worker 有这个风险。 |
| P2 工具链 | minimatch 9.0.9；[GHSA-g3hv-75wg-m249](https://github.com/advisories/GHSA-g3hv-75wg-m249)、[GHSA-c859-jr93-m5j4](https://github.com/advisories/GHSA-c859-jr93-m5j4) MODERATE | 11.0.1、11.0.8 | @typescript-eslint/typescript-estree 7.18.0 依赖 ^9.0.4，需跨 major；旧 3.1.5 锁条目不在这两条受影响区间。未验证恶意 glob 可达项目，仍须处理。 |

当前 PyPI JSON 与 OSV 完整查询未返回其他 Python 项的已知匹配；这不包含
底层动态库和未公开漏洞。npm 官方数据库的某些 CVSS 数值字段为 0，不能据此说无
风险；上述定性等级使用 GitHub Reviewed advisory，版本筛选根据实际数据。

### 3. 可兼容的单包候选及验证

在**独立 security review**分支基于 d9bebd8，执行 npm 的定向 lock-only update。
解析到兼容范围 7.1.2（本轮实际 registry 当前版本），只变
node_modules/cross-spawn 一个依赖记录、未改依赖列表/engines、未改 package.json。
[候选摘要](cross-spawn-candidate.json)含明确官方 tarball 和 SRI；二次官方
bulk 查该精确新版本返回无该包匹配，保留 ws/minimatch 的三条通知，未隐瞒。

隔离 Linux 实际 npm ci（禁止安装生命周期脚本）通过，Node benign 子进程
普通调用 smoke 通过，ESLint 与 53/53 unit tests、explicit preview 与 Cloudflare
双旗标构建通过，两个生成的站点目录都与 M23 对应产物逐文件**完全同字节**。
这些是兼容性/产物验证，不是 Windows 漏洞行为验证；没有运行任何利用样本、没有
修改系统、模型或旧站部署。未合并安全候选至原 integrated branch，不能称旧包已修。

### 4. 暂缓的修复及下一步

- pypdf 7.2.0 官方 wheel 的确存在（428,449 B，SHA-256
  5edb9b033dd55cecead9303370e6854c1a3b979669bde1c46024cde0228405b1；
  Python >=3.10，3.12无默认新依赖，PyPI 当前未返回该新版本已知匹配）。
  但它是 major 变更，PDF 提取字符顺序、换行、物理页、span locator、摘录哈希可能
  改变，与已批准 exact evidence 冲突。建议下一阶段用**新隔离 venv 和全合成正常**
  PDF 做 old vs new 逐页字段、Unicode/offset/edition/证据 ID、withdraw/no-hit、
  fixture deterministic creation 与现有 101 本机回归、资源限制测试。
  若完全一致，再建立新的可选 hash-locked reviewer candidate；否则明确重审/重新确认
  版次和材料，不自动重写审批或替换已发布旧 ZIP。不要制作或打开恶意 CMap 样例。
- Wrangler 最新官方 registry metadata 4.177.0 → Miniflare 5.20261217.1 →
  ws 8.23.1，说明上游有可选修复路径，但完整 Wrangler/miniflare/workerd 更新
  涉及其他工具与 Node >=22.19.0；另外分支验证，不覆盖旧 dev tool 或 release。
- typescript-estree 最新 8.79.0 已改 minimatch ^11.0.1，可解析 11.0.8；
  与旧 TypeScript ESLint 7/ESLint 8 组合兼容性待审核，不能只覆盖嵌套包。
- 不将 MCP 证据处理封装视为 PDF 解析沙箱。新真实资料审批先暂停未知来源文件读取，
  对 parser 采用限时、内存有界的独立执行及清楚的异常处理，未核验安全边界前不对外开放。

## 5. 许可证/notice 与分发

62 个 Python 分发条目都存在已观察到的许可表达/分类，但 61 条才记录许可文件名，
Windows pywin32 的 notice 文件未在既有元数据观察中列出；不得将空字段当成没有许可
义务。通常 MIT/BSD/Apache 等许可也要求相关 notice。Linux psycopg/psycopg-binary
的元数据表示 LGPL-3.0-only，需具体核对行为、再分发方式、附带组件及通知，而非只
看总体项目名字。npm 418 条中有 50 条缺少可见许可字段（多为未安装的可选组件），
294 已安装条目列有识别到的许可/notice 文件名；其他需进一步审查。
没有复制/读取大量第三方许可正文，也不作法律结论。用户自己的两个历史 wheel
是独立源 SHA 的内部构建，不假设公开仓库本身授予再分发许可；实际分发前应确认
项目许可证/第三方 notices、二进制附带依赖和全部必要条款。不要把软件许可证、
文献出版许可或外部模型数据处理许可相混。

本轮只发布安全候选源和元数据报告，没有公开新的 wheelhouse 或旧平台安装包。
原用户真实网站、主分支、旧 wheel、PDF 资料范围、Cloudflare、OAuth 配置、真实
外部服务及模型均未改变。当前不应把任何版本宣称为“无漏洞”或已完整通过安全审计。
