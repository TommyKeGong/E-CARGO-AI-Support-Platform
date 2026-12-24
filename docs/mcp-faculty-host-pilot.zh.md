# 面向导师的真实 AI 对照实验与首次接入计划

**状态：待选择实际宿主、账号和资料许可，尚未运行。** MCP 的 search/fetch 和本机保护已独立实测，不能把它说成 ChatGPT、Claude 或教授账号已连通。先区分我们正在解决的两个问题：(a) 将 E-CARGO 证据检索从本地 Qwen 生成解耦，让同一个已有 AI 访问授权文献；(b) 是否真的比不给资料或直接给资料更有用。只有真实宿主对照才能回答 (b)。MCP 本身也不是经过证明的 E-CARGO 优化算法。

## 1. 首次资格与连接验收，先不用真实学术材料

1. **你决定一个宿主与一个实际试用账号**：优先选教授本来在用、实际支持远端 MCP 的同一个 AI 和同一个可用模型，不让更强模型或不同套餐成为解释变量。没有模型 API Key 需要交给 E-CARGO；宿主账户能力、使用量限制及费用另外核实。若网页不支持自定义连接，可以先用已验收的 Windows 73cf201 虚构本机工具，但不能将它算作网页测试。
2. 选一个独立受保护的 HTTPS 测试入口及真实身份方，按[公共 metadata 审阅和现场验收](mcp-remote-pilot-audit.zh.md)核对实际 OAuth 授权、PKCE、正确资源/客户端/读者/范围与当前撤权。新 Linux 09e46d7 轮包的本机 managed 组合已实装验收；它**仅回环**，不通过改 DNS、忽略 TLS 或改老网站会话来实现远端。只有实际选择身份服务、云端/私有运行环境并经批准，才能实施公网 canonical/私有入口和实际身份供应商整合。先不购买服务、不开放真实文件、不停老站。
3. 真实宿主先用虚构材料登录、search、fetch，核对精确返回，测试未知文档、另一未获准身份、撤权后同一和新会话再次取证失败；另一仍获准的读者继续可用。必须取得真实宿主调用记录及受保护服务的最小元数据，否则连接未验证。UI/健康接口打开或模拟身份试验不算通过。撤权只阻止未来访问，不能追回已交付的字词。

## 2. 两段真实材料的有界试用（并非当前外传许可）

若第1阶段成功，以下两段是可优先评审的**候选范围**，它们已经通过本机人工取证；具体接收方、用途和外传审批仍需用户逐项选择。两份原版 CC BY 4.0 PDF 均为确切哈希，在本机独立备份保存。以下仅定位元数据，不含摘录原文：

| 候选 | 精确范围与验证依据 |
|---|---|
| AGRA, [10.3390/app162010298](https://doi.org/10.3390/app162010298) | 35页固定版 SHA `758cb987c81a620ca589cf6eb49fc70cd55d0f5c419993b0ba3d630a2a1a8d14`；归一化物理页1 `p1:889-1273`，384 字符，摘录SHA `9f26eacd274217868f5d1260487a9b3719f3d668d66196f59fca6d670e008c98`。 |
| Construction training, [10.3390/buildings13020482](https://doi.org/10.3390/buildings13020482) | 16页固定版 SHA `c35926967506fa6c9d8968c07bb3d0a5e8632fa556cf2a9f0a8878ea0cb99be3`；归一化物理页1 `p1:1178-1638`，460 字符，摘录SHA `8b042ce513a92b8f8077f2bfeafa52611145d48b55eb7ed8cdc9628077f670a9`。 |

两个固定片段合计844个正文字符，允许的正文预算可固定为844并另外声明标题/出处等元数据的格式；不得增发 PDF 或其它 chunk。[待审核的元数据工作表](../evaluation/mcp_host_pilot_recorder/source-candidates-review.json) 默认全部未批准、不运行，不是配置文件。J5a [本机人工回执](../evaluation/mcp_local_paper_manual/observed-windows.json) 与 J3 [候选取证记录](../evaluation/mcp_local_paper_trial/observed.json) 均不批准某实际商业宿主。新的真实授权与真实宿主所见的取证ID必须在实际发行时重新核实；版本化哈希、确切范围必须保持。保留选定授权理由、批准的接收方和读者、允许用途、撤权方式，敏感字段不进Git。

下面三道是可手工快速检查的初步问题示例（英文、非公式），已有类似本机测试，**只用于接入 smoke，而非独立学术 holdout**。先由用户或独立评审核查这两段是否足够支持前两道的确切要点，不能事后修题；不充分的题目可在真实首次运行前标明测试边界。

- How does adaptive group role assignment reduce project makespan?
- How does a training plan support role assignment and personnel development in the construction model?
- What measured change in real-world construction project completion time does the approved excerpt report after field deployment? (Evidence-insufficient control; do not fabricate a number.)

## 3. 同一 AI 的三个公平条件

| 条件 | 给同一模型什么 | 说明 |
|---|---|---|
| A `no_material` | 相同英文问题和相同固定回答指令，**不提供材料，不可调用检索工具，不复用聊天** | 模型可用自己的参数知识，不应伪称取证。观察其本来的知识/推理能力。 |
| B `direct_material` | 相同问题和指令，直接给完整的同一小型批准摘录池及出处，禁用其它检索 | 不是提前看答案手选的证据，也不是完整PDF上传。它测同模型直接获得资料后有多有用。 |
| C `mcp` | 相同问题和指令，允许模型通过真实 MCP search/fetch，面对 B 的**完全相同授权池与正文预算** | 观察宿主实际调用了哪些工具、取了哪些ID、是否精确引用。没有使用工具或只 search 未 fetch 是可观察到的实验结果，而不是删去失败题来提高分数。 |

三条件只改变资料获得方式，不改变宿主、可见模型名称/版本、账号、固定系统/用户指令、网络/搜索/记忆等有效设置、回答长度预算及精确问题。每条件从独立新对话开始，避免跨聊天记忆和旧上传文件影响；关闭其它资料/联网工具若所选实际宿主允许，不可核实便记录 `unobservable`、而不是假装可控。使用同一固定数值的正文预算和相同目标回答字数（例如180个英文词），**不把字数要求称作真实可控 token 上限**。若无法禁用工具、确认实际模型/资料权限、观察预算或工具实际记录，明确标出缺失；不要把其它模型、另一个宿主或网页与API默认配置混为同一次因果对照。对链接引用是否展示、用户是否读到以及模型是否真正关注材料分别记录。C 实际得到的摘录数量不强行等于 B 的全部材料。

共同英文提示（试验前冻结原字节 hash；三组完全相同）：

> Answer the question in English in no more than 180 words. Use the approved scholarly evidence when available. Distinguish established facts from uncertainty; give source and location for evidence you cite. If the available material does not support the requested claim, explain what is missing. Do not invent evidence or a measurement.

初次 smoke 3题×3条件=9次实际回答；独立正式 pilot 12道新英文非公式题×3条件=36次实际回答，独立统计单位是12个题目族而非36条回复。正式题由我们先从权威获准资料和独立理论问题拟定，再请导师只核最关键答案、术语边界和出处，不把给导师出题当成我们的成果。正式题目不复用参与开发/检索排名调优的CE1/P1等题；扩展题库须另定授权和固定预算。如果完整的批准资料池不能在 B 的预算和同宿主限制内等量提供，不能做上述“相同池”公平结论；另登记为独立较大语料研究，直接参考/选段的 oracle 条件要明确是否有额外信息，不能混算。

**记录顺序**：`evaluation/mcp_host_pilot_recorder/plan_order.py` 只读取预先独立冻结的12或3个 `{"id","question"}` 本地 JSONL 及SHA，生成平衡三条件顺序：3题时三个循环次序；12题时六种排列各两次。固定ID排序赋予这些次序，每个条件在第一/二/三位置出现相同次数，输出一律 `not_run`，没有真实host或分数。排序不是随机抽样，也不消除全部会话模型波动，时间/模型切换另行记录。

## 4. 评价指标和给导师看的表

- 事先冻结每题必需的独立知识点、可核验参考答案和出处。独立评价者先对隐去条件标签的回答检查各点是否正确、部分、缺失以及实质错误/误导；另由证据审查人核对实际交付的原文是否支持每个论点和引用版次/页码是否正确，对于无资料组则引用指标可能不适用。揭示条件所需的工具链信息留给证据审查；不宣称完全或人类双盲。
- **完整准确性**：所有要求点正确且没有实质错误；**证据支持**：实际给模型的资料支持论点；**精确引用**：页、版次与位置、引用本身有无正确。记录不存在或看不到证据及缺证据控制的实际澄清，而不是将一个相关片段或HTTP200算正确。另列工具次数/取回字符/实际等待时长、模型/账户成本若可观察、是否易用、不合并为单一分数。
- 用[离线三条件记录器](../evaluation/mcp_host_pilot_recorder/README.md)保留每条件计划数、实际完成数、可核实材料曝光及trace、独立评分及匹配可比题数。真实记录在获准私有位置，只保存所有请求/回答的摘要hash和证据ID/哈希来生成元数据表；原回答/真实获准材料不进Git。任何不可观察或未获审批记录单列，不能计零分，也不能计成功。只有全部匹配条件才比较配对评分。
- 报告 A 对 B（直接给资料的效果）、A 对 C（自然使用 MCP 的总效果）、B 对 C（同资料池不同取得方式）。三条件均用同一可见宿主模型，才能尽量隔离资料供给路径。首次样本量小，列逐题改善/持平/下降、完整正确的每组分数、证据/引用支持及限制，不以它做统计显著或普遍优越性结论。Wider product/model comparison belongs in a separately preregistered study.

### Short English protocol for a supervisor's review

The project now separates the E-CARGO evidence tools from answer generation. The local MCP implementation has been exercised on isolated software and synthetic or licensed research excerpts, but we have not connected a real external AI host or measured its answers. In a first authorized pilot I propose comparing the same hosted model in independent conversations under three conditions: no supplied material, the same small approved excerpt set provided directly, and access to that excerpt set through MCP. I would independently prepare and freeze English non-formula questions and reference claims, counterbalance arm order, and measure answer correctness, support by actual delivered evidence, citation location, tool usage and any incomplete or unavailable evidence. Missing settings or traces would be reported separately rather than counted as success or failure. The initial three-question connection smoke would be descriptive; a separate, independently designed twelve-family pilot would evaluate quality. The recent CE1 retrieval result illustrates why this separation is important: two masked reviewers' jointly credited support increased from 7 to 10 of 21 groups in the eligible corpus and 2 to 3 in the delivered pack, yet complete delivered evidence remained 1 of 10 questions. This is not a demonstrated E-CARGO-based improvement to RAG or a comparison with GPT.

I would first prepare a candidate reference with the authoritative distinctions between ordinary GRA and GMRA, qualification and assignment constraints, and basic E-CARGO/RBC concepts. The original book and rights-restricted material will not be released by default. A short independent, properly attributable glossary of explicitly approved theoretical definitions or exact permission for the needed excerpt would let us distinguish missing coverage from retrieval and model limitations. Once the model, recipient and approved excerpt scope are chosen, the real pilot and its frozen grading rules can be reviewed and executed. No faculty contact or real usage was made by this proposal.
