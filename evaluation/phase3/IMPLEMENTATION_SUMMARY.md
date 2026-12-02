# Phase 3 实施摘要

## 范围

本阶段建立了隔离于在线 RAG 路径的检索/推理评测工具和记录。没有修改 FastAPI、Worker、前端、Cloudflare、Access、Tunnel、Service Token、`.env`、PostgreSQL schema、论文 chunk 或 embedding。在线检索仍使用原 dense pgvector 排序。

## 已完成

- 创建 32 条 E-CARGO 评测问题：28 条带自动提议的相关来源，4 条 unsupported/false-premise。所有标签都保持 `automatically_proposed`；没有人工标签，正式相关性指标因此为 `null`。
- 实现可复现只读检索 runner，对比 dense、精确缩写扩展、dense phrase、PostgreSQL FTS、RRF k=20/60/100、hybrid phrase 和 intent/source diversity。输出每题 top-20、真实 cosine、排名、延迟和 CSV。
- 添加保守的 GRA/GMRA/RBC/E-CARGO 扩展、确定性 intent fallback、phrase/bigram 信号、RRF 和 source round-robin 实验函数及单元测试。这些实验都没有接入线上默认路径。
- 使用 `websearch_to_tsquery('simple')` 与正则清理后的 OR 词项进行 FTS 候选测试；没有建索引或更改数据库。Planner 对 dense 和 FTS 均使用 sequential scan。
- 对 `What is the E-CARGO model?` 做 3 次顺序 Qwen 测试：当前 provider 配置、`think:false`、缩小 evidence。记录 Ollama 数值 telemetry 和结构引用校验；不保存回答文本或论文段落。
- 添加 benchmark 标签复核 CSV 和 citation claim-evidence 复核队列。语义支持、事实正确性、unsupported false acceptance 仍待人工复核。
- 审核数据完整性：25 papers、1,012 chunks、1,012 pinned embeddings，所有 27 个评测目标 chunk ID 都存在。数据库事务为 read-only，未重建或覆盖数据。

## 结果与部署决定

在自动提议标签上，Hybrid RRF + phrase 的 proxy chunk Recall@3 为 0.500、MRR@5 为 0.430、nDCG@5 为 0.492；dense 对照为 0.143、0.077、0.119。但这些不是人工验证指标，且最新检索 p50 从 dense 的 21.8 ms 增至 hybrid 的 285.7 ms。当前数据不足以证明这是生产收益，因此保留 dense live strategy，不部署。

Qwen 三个 profile 都返回 `answered`，每个有 1 条结构有效引用且无无效引用。当前设置用时 55.29 秒，`think:false` 1.87 秒，缩减上下文 24.15 秒；每种配置只跑一次，默认未设置 `think`，而回答的语义支持没有人工核验，因此未修改 provider 默认参数。

当前 API 容器健康检查 HTTP 200；在当前 VS Code 集成浏览器中读取到开发站点 `/api/health` 的 JSON `status: healthy`。本轮没有重新验证首页 UI 或网页问答；没有部署。现有 Worker `API_ACCESS_READY=true`，`SITE_ACCESS_READY=false` 保持不变。

## 检查命令与实际结果

- `docker compose -f docker-compose.yml -f docker-compose.cloudflare-dev.yml run --rm --no-deps -e PYTHONDONTWRITEBYTECODE=1 -v <evaluation/phase3>:/phase3 api python -m unittest discover -s /phase3 -p 'test_*.py' -v` — 9 tests passed。
- Full backend plus Phase 3 pytest suite — 70 passed in 2.19 s. The disposable test container used `RAG_PROVIDER=mock` and the configured local frontend origins.
- Ruff format/check on all 12 Phase 3 files — passed.
- 同一临时容器对 4 个 Python 文件执行 `py_compile` — `compile_ok=4`。
- `python /phase3/run_retrieval_benchmark.py` — 32 questions、256 strategy rows；正式指标为 null；读事务完成。
- `python /phase3/profile_qwen.py` — 3 次顺序 Qwen 请求均 `answered`，valid/invalid citations 分别为 1/0。
- `GET http://127.0.0.1:8000/health` — HTTP 200；容器 `api`、`db` healthy，`cloudflared-dev` running。
- `EXPLAIN (FORMAT JSON)` — dense/FTS 使用 sequential scan；HNSW 未被当前 planner 选用。

## 主要文件

- `benchmark.jsonl`, `benchmark_annotation_queue.csv`, `baseline_config.json`, `experiment_registry.json`
- `retrieval_experiments.py`, `run_retrieval_benchmark.py`, `profile_qwen.py`, `test_retrieval_experiments.py`
- `baseline_retrieval.json`, `baseline_retrieval.csv`, `baseline_report.md`
- `RETRIEVAL_COMPARISON.md`, `INFERENCE_PERFORMANCE.md`, `CITATION_EVALUATION.md`, `citation_review_queue.jsonl`
- `architecture_audit.md`, `retrieval_inventory.md`, `FINAL_REPORT.md`, `PROJECT_STATE.md`

下一步先人工确认 benchmark relevance 和证据充足性，然后建立 held-out 测试集；在这之前不切换线上检索、thinking 模式或证据预算。
