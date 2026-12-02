# E-CARGO RAG Phase 3 — 最终报告

日期：2026-12-02
仓库 revision：`a38a8823577056a74e19ce6e79eed0309835e87a`
范围：本地只读检索评测、有限 Qwen profile、测试和文档；未部署。

## A. 执行摘要

已完成只读语料审计、32 条 provisional benchmark、可复现 dense/hybrid 检索对照、三种有限 Qwen 设置的实际调用、结构引用回归测试和项目状态文档。没有修改在线后端或 Worker 代码，也没有更改 Cloudflare、`.env`、数据库 schema、论文、chunk 或向量。

在自动提议的相关标签上，hybrid RRF + phrase 得到最高 proxy 指标，但 FTS 未建索引，p50 延迟约 290 ms，而 dense 为 23 ms。32 条标签中没有人工验证项，所以这些指标不能证明真实检索质量提升。线上继续使用现有 dense 检索，未部署候选策略。

三个 Qwen profile 都返回 `answered`，各有 1 条结构有效引用、0 条结构无效引用；没有保存回答文本，语义支持和事实正确性未经过人工复核。`SITE_ACCESS_READY=false` 保持不变，`API_ACCESS_READY=true` 保持现状。

## B. 架构审计

| 组件 | 原始行为 | 本阶段改动 | 当前状态 |
|---|---|---|---|
| 查询理解 | 无 | 独立评测模块内的 intent 分类与保守术语扩展 | 未连接生产 |
| 检索 | 单路 pinned 384-d pgvector cosine | runner 对照 dense、hybrid FTS/RRF、phrase 和来源多样性 | 生产仍为 dense |
| 证据选择 | 最多 3 条、3,600 字符、相似度阈值 0.45 | 记录候选选择数；另测一次缩减 context | 生产规则不变 |
| 推理 | Ollama `qwen3:4b`、JSON schema、temperature 0；thinking/context/output 上限未显式设置 | 通过现有 provider 做 3 个顺序 profile，捕获数值 telemetry | 参数未改 |
| 引用 | request evidence + PostgreSQL 的 document/chunk/page 结构校验 | 增加 evidence_ref 映射和越界拒绝回归测试 | 规则未放宽 |
| 数据库 | PostgreSQL/pgvector，现有 HNSW | read-only counts、fingerprint、EXPLAIN | 未写入/迁移 |

详细内容见 `architecture_audit.md` 与 `retrieval_inventory.md`。

## C. Personal RAG 技术迁移

Personal RAG 只读检查后，本阶段仅在评测模块中改写了通用技术：精确缩写扩展、确定性 intent、phrase/token 词法信号、来源 round-robin 和 benchmark runner。没有复制其 profile/publication 业务路由，也没有把其 Recall 数据迁移为 E-CARGO 结论。

E-CARGO 保持 GRA 与 GMRA 不混同、RBC 与 E-CARGO 不混同；`CT` 因歧义不自动展开。扩展和分类没有接入在线请求。

## D. 检索 benchmark

共有 32 条问题：28 条带自动提议相关来源的支持型问题，4 条 unsupported/false-premise。27 个唯一目标 chunk ID 全部在数据库中。所有标签均为 `automatically_proposed`，人工验证数为 0，因此正式 Recall/MRR/nDCG 都为 `null`。下表只是 proxy 诊断：

| 策略 | Document Recall@3 | Chunk Recall@3 | MRR@5 | nDCG@5 | 检索 p50 |
|---|---:|---:|---:|---:|---:|
| Dense baseline | 0.798 | 0.143 | 0.077 | 0.119 | 21.8 ms |
| Domain-expanded dense + RRF@60 | 0.798 | 0.071 | 0.063 | 0.108 | 30.9 ms |
| Dense + phrase | 0.726 | 0.071 | 0.056 | 0.094 | 21.8 ms |
| Hybrid RRF@20/60/100 | 0.792 | 0.429 | 0.292 | 0.380 | 285.7 ms |
| Hybrid RRF@60 + phrase | **0.827** | **0.500** | **0.430** | **0.492** | 285.7 ms |
| Intent + hybrid + phrase + source diversity | 0.798 | 0.357 | 0.320 | 0.382 | 299.6 ms |

Hybrid RRF 的三种 k 在展示的 proxy 指标上相同。最高分的 hybrid phrase 约比 dense 慢 13 倍；同时标签未经人工复核，故不选为生产策略。分题 top-20 与 p95 数据在 `baseline_retrieval.json` 和 `baseline_retrieval.csv`。

## E. 查询扩展与意图

- 只扩展验证过的 E-CARGO/RBC/GRA/GMRA 精确缩写/全称，最多两个扩展；`CT` 不自动扩展。
- GRA → Group Role Assignment；GMRA → Group Multi-Role Assignment；RBC → Role-Based Collaboration；E-CARGO 会加入其全称词项。
- 规则分类器在没有明确线索时回退 `general`；已移除“所有 how does 都是 algorithm”的宽泛规则。
- 自动提议标签显示领域扩展没有改善 proxy 指标。意图/来源多样化结果混合，未证明相对 hybrid phrase 的收益。
- 缩写区分、歧义回退和 RRF/phrase 行为包含在 9 个回归测试中。

## F. Hybrid Search

评测使用 `websearch_to_tsquery('simple')` 与停用词过滤后的 OR 词项，FTS 与 dense 采用 RRF rank 融合，再以小权重进行 phrase 重排。所有 query 参数绑定，没有建表或索引。`EXPLAIN` 显示 FTS 顺序扫描；p50 约 290 ms。自动标签下 hybrid phrase 值得人工复核，但尚不应部署，也未创建 GIN 索引。

## G. 学术证据与结构

- 数据库有 25 篇论文、1,012 个 chunk、1,012 个 pinned embedding；27/27 个评测目标 chunk ID 存在。只读事务没有数据写入。
- `paper_sections` 为 0，故不能可靠判定相邻 chunk 是否处于同一章节；邻接扩展和 contextual retrieval 未实施或比较。
- 之前审计发现 `Liu-Huang-Zhu-2020-TASE-TSTA.pdf` 首段和若干数学内容存在控制字符/公式抽取问题。本阶段未重新解析 PDF、未重灌 chunks/embeddings。
- 25 条记录的 title/year/venue/DOI 均为空；文件名仅作为来源 locator，不能据此推断书目信息。
- 数据有 HNSW，但本次 1,012 向量的 dense `EXPLAIN` 使用 sequential scan + sort。当前规模下这是实测计划，不代表更大语料的计划。
- Contextual Retrieval 的方法是为 chunk 检索表示补充 chunk-specific context；当前没有可靠章节元数据可用于安全构造该内容，因此推迟。[Anthropic 方法说明](https://www.anthropic.com/research/contextual-retrieval)

## H. Qwen 性能

同一问题 `What is the E-CARGO model?` 顺序跑三次，每配置一次：

| 配置 | 总 Ollama 时间 | 首次加载 | Prompt tokens | Eval tokens / tok/s | valid / invalid citations |
|---|---:|---:|---:|---:|---:|
| 当前 provider 配置 | 55.29 s | 6.95 s | 1,364 | 3,383 / 70.734 | 1 / 0 |
| `think:false` | 1.87 s | 7 ms | 1,364 | 101 / 75.625 | 1 / 0 |
| Evidence 缩至 1,800 字符 | 24.15 s | 9 ms | 690 | 1,802 / 75.078 | 1 / 0 |

Provider 没有显式设置 `think`、`num_ctx`、`num_predict` 或 `keep_alive`。`think:false` 在这一次测量里明显更快，但回答文本未保存，质量没有人工审阅，且三项只跑一次、顺序固定，所以未改线上默认值。`ollama ps` 前后没有常驻模型；`nvidia-smi` 前后分别为 37%/41% GPU 利用率、1,415/1,500 MiB 显存占用，不能归因到某次 Qwen 调用。

本轮调用使用已有 Ollama provider 和实际 PostgreSQL 证据/校验，但没有提交网页问答，也没有从 UI 验证问答显示。自适应检索或 Self-RAG 训练未执行；Self-RAG 方法依赖模型训练出的 reflection tokens，不是简单改变 provider 的 `think` 参数。[ICLR 2024 Self-RAG](https://proceedings.iclr.cc/paper_files/paper/2024/file/25f7be9694d7b32d5cc670927b8091e1-Abstract-Conference.html)

## I. 引用质量

结构有效性和语义支持分开统计。三次 Qwen 调用各 1 条结构有效引用、0 条结构无效引用。由于没有保存生成回答或 evidence 原文，语义支持率、unsupported claim 率、回答正确率和 false abstention 均未测量。`citation_review_queue.jsonl` 记录三项待重新展示给人工审核；现有引用验证逻辑未修改。

RAGChecker 强调用 claim-level 检查细分检索与生成问题；本项目没有把结构有效误报成事实正确，也没有运行自动 LLM judge。[NeurIPS 2024 RAGChecker](https://proceedings.neurips.cc/paper_files/paper/2024/hash/27245589131d17368cccdfa990cbf16e-Abstract.html)

四个 unsupported/false-premise 问题在 dense selector 中仍各得到 2–3 条证据；这不是“回答成功”的证明，也没有对这些题调用 Qwen，因此无法统计错误回答率。

## J. 测试

- 单元/合同测试：9 项全部通过（缩写边界、intent fallback、phrase score 范围、RRF、source diversification、MRR/nDCG、有效 evidence_ref 映射和越界拒绝）。
- Python 编译检查：4 个评测 Python 文件通过 `py_compile`。
- 检索 benchmark：32 条、8 种策略、256 行 CSV；只读 PostgreSQL 事务；正式指标仍为 null。
- API 容器 `/health`：HTTP 200；Compose 中 API/DB healthy，`cloudflared-dev` running。
- Cloudflare Access 未修改。当前 VS Code 集成浏览器的开发站点 `/api/health` 页面显示 JSON `status: healthy`；该浏览器快照没有捕获 HTTP 数字状态码。本轮未重新加载前端首页或提问。

执行命令见 `IMPLEMENTATION_SUMMARY.md`。

## K. 部署

- 后端代码：未修改、未重建、未部署。
- Worker：未修改、未部署；没有读取或写入 Worker Secrets。
- `API_ACCESS_READY=true`、`SITE_ACCESS_READY=false` 沿用现有配置；没有改变 Access、Service Auth、Tunnel、DNS、Personal RAG 或生产站点。
- 本地 Docker 服务保持运行，数据库 volume 未重建。
- 当前端到端：本地 provider→Ollama→PostgreSQL 证据选择→引用验证已实测；实际网站 UI 的本轮问答尚未测，不能声称部署后网页输出了本轮答案。

## L. 本阶段重要文件

- 基准及运行结果：`benchmark.jsonl`、`benchmark_annotation_queue.csv`、`baseline_retrieval.json`、`baseline_retrieval.csv`、`baseline_report.md`。
- 评测实现：`retrieval_experiments.py`、`run_retrieval_benchmark.py`、`profile_qwen.py`、`test_retrieval_experiments.py`。
- 比较/诊断报告：`architecture_audit.md`、`retrieval_inventory.md`、`RETRIEVAL_COMPARISON.md`、`INFERENCE_PERFORMANCE.md`、`CITATION_EVALUATION.md`、`citation_review_queue.jsonl`。
- 配置/交接：`baseline_config.json`、`experiment_registry.json`、`IMPLEMENTATION_SUMMARY.md`、仓库根目录 `PROJECT_STATE.md`。

## M. 后续五项建议

| 排名 | 工作 | 预期影响 | 复杂度 | 风险 | 证据 |
|---|---|---|---|---|---|
| 1 | 人工审核当前 32 条 query、相关来源、必要 claims 和 `sufficient_evidence`，再留出 holdout | 高 | 中 | 低 | 当前 0 条 human-verified；指标全部 proxy |
| 2 | 对 benchmark 目标 chunk 的公式/控制字符与 PDF 页面逐条核对，先报告缺陷再决定是否重解析 | 高 | 中 | 中 | 数学抽取已有控制字符，元数据/章节缺失 |
| 3 | 在人工验证集上复测 hybrid phrase，并评估持久化 tsvector/GIN 的读延迟 | 中高 | 中 | 中 | proxy 指标上升，但 FTS p50 约 290 ms、未索引 |
| 4 | 多次随机顺序对比 `think:false` 与当前设置，人工评分事实支持/完整性后再决定是否加显式 provider setting | 高 | 低到中 | 中 | 本次仅每档一次；延迟差异很大但语义未复核 |
| 5 | 在有章节元数据后评估邻接/contextual evidence 与 adaptive evidence budget | 中 | 中高 | 中 | 当前 `paper_sections` 为空，安全边界不足 |

**部署结论：** 当前证据不足以改变生产检索或 Qwen 默认设置；保留现有 dense 策略，不部署 Phase 3 候选。等待人工 benchmark 与语义引用复核后再做下一轮。
