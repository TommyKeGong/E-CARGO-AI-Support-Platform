# E-CARGO MCP 学术问答评估：从实际宿主到可信证据（M21）

## 教授汇报摘要

之前真实 Codex 宿主试验只证明了模型能调用 MCP 搜索、获取和引用受控虚构内容，
不能证明 E-CARGO 理论问答更准确。Research Copilot 的旧实验另有检索/生成评估，
但模型、证据范围和宿主不同，不能直接作为新 MCP 的性能结果。
本轮补上可执行的**受控三臂比较与证据链审计扩展**，使后续能区分：

- 模型自身能否回答（同一模型闭卷）；
- 当专家验证的必要证据准确送入时，模型能否正确回答（直接证据 oracle）；
- 用户自己的同一模型通过 MCP 查找和获取，是否能达到接近 oracle 的效果。

目前只有虚构记录/逻辑测试通过，未执行真实学术问答，也无新增文献授权；
没有准确率改善或优于 GPT 的结论。

## 沿用已有成果，不重新发明评估器

已有[语料检索评分](../mcp_academic_scope/scoring/README.md)通过多个替代证据组判定
检索是否覆盖答案必要点，[独立人审说明](../benchmark_v1/HUMAN_REVIEW_GUIDE.md)
明确盲审、证据核对和真实 oracle 执行前提；[三臂记录器](README.md)已有公平条件、
人工点级 rubric、报告分母和 12 题平衡顺序。
历史真实[Codex 连接试验](../../docs/mcp-codex-host-pilot.md)通过虚构正例与无命中对照，
后续采用[独立审查的三源 fictional host](../../docs/mcp-reviewed-fictional-host.md)真正
发出宿主模型调用；这些为连接测试，未盲审学术答案。
本轮不重复任何模型调用，不把历史架构/连接成功混成质量样本。

新增针对原记录器四个实际缺口：

1. 旧 direct_material 要求把整个可授权池直接交给宿主，不适合较大实际目录；
   新扩展允许预先独立审查、逐题固定的充分 oracle 子集（仍是同一权限范围）。
   原调用路径/旧格式不变。
2. 对每题必要点记录一组或多组可替代证据，区分搜索返回与本轮实际提供/获取，
   不将正确 locator 作为答案成立的充分条件。
3. 对搜索、提供/获取和回答的引用校对精确证据 ID、来源、版次哈希、物理页和
   页内字符区间、片段哈希、当前课题轮次、匿名接收者、授权快照哈希。
   不匹配、上轮陈旧引用和未获取引用分别记录；未经当轮授权核对的证据不参与召回。
4. 模型执行来源（actual_host、scripted_fixture、model_double、unobservable）、
   真实 trace/answer/claim 摘要、独立且盲审的人类领域复核、未知/漏审标记；
   虚构、测试双写或不透明记录永不出真实答案正确率。保留需人审的 unsupported
   和未审项目，正确页面号或无引用错误不能推导语义正确。

## 冻结协议（待正式试验前由操作者和领域审查者确认）

- [12 个英语非公式拟题](educational-question-draft.jsonl)：9 个常见概念/区分/约束
  问题，2 个需要限制结论或证据不足的控制，1 个缺少指代的控制。
  此为新写的问题草案，不是此前私有题库或专家金标，不宣称 9 题均已有证据。
  在查看宿主回答之前，按 M20 的基础来源计划核对问题、证据充分性和实际权限，
  冻结题目、必要点、每点替代证据组合和对应独立审查记录；缺乏证据者保持 HOLD
  或预先标记不足，不能事后改题/换分母。确认不是对既有 12 题的独立 held-out 重复
  （原题库未复制/导出），否则报告为诊断集。
- 冻结同一实际宿主、同一显示模型/版本/设置、同一系统提示及数据处理权限，
  关闭其他检索与记忆（宿主不支持或无法确认则 unobservable），每臂新会话。
  根据宿主可观测能力使用相同输出预算，例如 400 tokens；直接与 MCP 都给予
  至多 3 个批准证据段/2,400 字符的同一上限（预声明允许最多 4 个 search
  和 6 个 fetch；另外记实际开销，诊断超限），闭卷材料数 0。
  上限在正式冻结前确认，不宣称当前已能强制宿主产生特定 token 数。
- **no_material**：同模型闭卷，不传文献、不许调用 MCP；
  **direct_material**：独立源审查者先选必要证据的最小充分组合，仅交该组合；
  **mcp**：允许同一已批准证据全集，通过 MCP 自主查询/获取，不提示答案或金标 ID。
  记录实际看见内容，搜索结果若仅候选元数据不算全文提供；证据不足对照的 oracle
  子集为空。模型猜对/检索不到本身不等于充分证据。若 oracle 不可能在预算内完成，
  保留为预算诊断或在预冻结时 HOLD，不用看完回答再删题。
- 沿用 plan_order.py：12 题的三臂排列六种各两次，共 36 个预计划的独立宿主轮次；
  不将重复轮次算成不同问题。每个条件相同题目措辞、相同输出上限。
  这是平衡顺序，不是独立随机抽样。先 3 题连通烟雾，独立质量题不用于调试。
- 盲审者阅读匿名回答/本题证据，对照预先确定的必要点，标记 met/partial/missing；
  对实际声明逐项确定 supported/partial/unsupported/not_assessed；
  审查引用来源和范围、无证据诚实限定、错误前提、是否引用过时/未提供材料。
  内容正确性与证据支撑度、定位命中、授权拒绝是不同指标。未完成人审的答案不计正确率。
- 三臂试用之外，另设跨轮上下文控制（前一轮材料不应自动用于新题，模拟 source switch
  或撤回）及伪引文控制（正确事实但错误页码、真实 ID 但未获取/错误版次）。
  这些是单列可靠性/机制测试，与 36 个独立主试验不能混合计数。实际用户宿主
  是否重置上下文需要现场观察，不承诺清除第三方已持有数据。

## 记录和执行

1. 先离线填旧三臂 preregistered 元数据，私下保留原问题、答复、来源文字和审查意见。
   新扩展中 preregistered 包含匿名 recipient、authority_sha256、sources、questions、
   tool_budget、passage_budget 和 legacy_prereg_sha256（旧 preregistered 对象的 canonical JSON SHA-256）。
   对自身不含 manifest_sha256 字段的 canonical JSON 作 SHA-256，**在任何宿主
   执行前**把该摘要单独存档，作为 CLI 的独立预登记 pin；实现使用 Python
   json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=True) 的 UTF-8。
   真实许可、接收者资格和授权审查在实际服务进行；散列只是核对预登记资料，不是
   签字、数字签名、真实服务授权或法律证明。
2. questions 元素包含 id、kind（answerable/insufficient/missing_referent）、
   question_sha256、groups（必要点→可替代 ID 组合数组）和 oracle_ids。
   source 行包含 id、source（匿名源标识）、edition（版次 SHA）、
   page（物理页）、start/end（同一书页 Unicode 字符的零基半开定位）、sha256（片段摘要）。
3. 用宿主真实事件和服务端已验证权限记录形成匿名元数据；每条 receipt 绑定 evidence 行、
   当前 turn、recipient、authority_sha256。actual_host 需要 trace_sha256、
   answer_sha256；每个 claim 记录匿名 id、claim_sha256、rubric point IDs 和引用 receipts，
   semantic_status 仅来自复核者独立判断。无权外发时不要运行。
   注意 retrieval/fetch/answer hash 是操作者已观察到的原始证据摘要，扩展不会验证远端
   日志真伪、签名或实际模型身份；不完整观察用 null，不将其伪装为 0。
   原记录 digest 是运行后完整旧 JSON 的 exact bytes SHA-256；不要从已生成回答
   重建预登记摘要。不同用户/授权状态或版次用独立研究 manifest，不复用权限快照。
4. 执行 CLI，替换为自己的私有本地路径和已预存摘要：

       python -B claim_receipts.py base.json extension.json --manifest-sha256 <pre-frozen pin>

   非法输入退出 2，不输出敏感字段。原 recorder.py 仍可单独执行。公开仓库只保留虚构
   样本和聚合结果；真实记录留在已授权私有空间，禁止存 token、真实账号标识、
   原文、回答文字或私有语料文件路径。
5. 报告只使用完整观察值。主报告区分检索/提供的分母，覆盖组数、完整题数、引用 receipt
   命中/错误、不足控制的声明（honesty 仍需人审）、错误权限/轮次、时延与实际 tool calls。
   只有三臂均为实际宿主、完整 trace 和独立盲审且满足公平契约的题，
   才汇总正确率与点级支持。不能因 MCP 失败或无命中删掉实测回答；若授权/trace 发生
   违规，应单列失败并作为产品风险，不能隐藏使指标看起来更高。
   小样本进行配对描述统计，不能给出 SOTA 或统计显著的优势结论。

## 本次观察

- 新测试 10 项，含 5 个 locator/hash/authority/source/turn 子例；
  旧 recorder 10 项、顺序规划 3 项，合计 **23 项 unittest 通过**。
- 实际 CLI 虚构例输入两项问题，首题三臂，第二题尚未运行；只有虚构 receipt，
  实际答案正确率为 null、真实质量配对 0。CLI 重放输出完全一致，错误 pin 返回 2。
- 12 拟题顺序规划 36 个明确 not_run 槽位。未调用真实模型、未做新检索或授予真实资料权限。
