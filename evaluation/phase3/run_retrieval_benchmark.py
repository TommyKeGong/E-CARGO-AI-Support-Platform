"""Read-only dense/hybrid retrieval benchmark for the existing E-CARGO corpus."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import statistics
import sys
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic
from typing import Any

sys.path.insert(0, "/app")

from retrieval_experiments import (
    binary_rank_metrics,
    classify_intent,
    diversify_by_source,
    expand_domain_query,
    phrase_match_score,
    reciprocal_rank_fusion,
)
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db import create_database_engine
from app.embeddings.local import (
    LOCAL_MODEL_ID,
    LOCAL_MODEL_REVISION,
    SemanticResult,
    get_local_encoder,
    validate_embedding,
)
from app.models import AcademicDocument, ChunkEmbedding, DocumentChunk
from app.rag.evidence import EvidenceSelector

HERE = Path(__file__).resolve().parent
TOP_K = 20
RRF_K_VALUES = (20, 60, 100)
STRATEGIES = (
    "dense",
    "domain_expanded_rrf60",
    "dense_phrase",
    "hybrid_rrf20",
    "hybrid_rrf60",
    "hybrid_rrf100",
    "hybrid_phrase",
    "intent_hybrid_phrase_diverse",
)
LEXICAL_STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "can",
    "does",
    "do",
    "for",
    "from",
    "how",
    "in",
    "is",
    "of",
    "on",
    "or",
    "the",
    "to",
    "what",
    "which",
    "who",
    "with",
}


def _embed(encoder: Any, query: str) -> list[float]:
    encoded = encoder.encode([query], normalize_embeddings=True, show_progress_bar=False)
    return validate_embedding(encoded[0])


def _dense_search(session: Any, vector: list[float], top_k: int = TOP_K) -> list[SemanticResult]:
    distance = ChunkEmbedding.embedding.cosine_distance(vector).label("cosine_distance")
    statement = (
        select(DocumentChunk, AcademicDocument.source_filename, distance)
        .join(ChunkEmbedding, ChunkEmbedding.chunk_id == DocumentChunk.chunk_id)
        .join(AcademicDocument, AcademicDocument.document_id == DocumentChunk.document_id)
        .where(ChunkEmbedding.model_id == LOCAL_MODEL_ID)
        .where(ChunkEmbedding.model_revision == LOCAL_MODEL_REVISION)
        .order_by(distance)
        .limit(top_k)
    )
    rows = session.execute(statement).all()
    return [
        SemanticResult(
            document_id=chunk.document_id,
            source_filename=filename,
            chunk_id=chunk.chunk_id,
            pdf_page_number=chunk.pdf_page_number,
            chunk_text=chunk.chunk_text,
            similarity_score=1.0 - float(cosine_distance),
        )
        for chunk, filename, cosine_distance in rows
    ]


def _cosine_for_ids(
    session: Any, vector: list[float], chunk_ids: list[str]
) -> list[SemanticResult]:
    if not chunk_ids:
        return []
    distance = ChunkEmbedding.embedding.cosine_distance(vector).label("cosine_distance")
    statement = (
        select(DocumentChunk, AcademicDocument.source_filename, distance)
        .join(ChunkEmbedding, ChunkEmbedding.chunk_id == DocumentChunk.chunk_id)
        .join(AcademicDocument, AcademicDocument.document_id == DocumentChunk.document_id)
        .where(ChunkEmbedding.model_id == LOCAL_MODEL_ID)
        .where(ChunkEmbedding.model_revision == LOCAL_MODEL_REVISION)
        .where(DocumentChunk.chunk_id.in_(chunk_ids))
    )
    rows = session.execute(statement).all()
    by_id = {
        chunk.chunk_id: SemanticResult(
            document_id=chunk.document_id,
            source_filename=filename,
            chunk_id=chunk.chunk_id,
            pdf_page_number=chunk.pdf_page_number,
            chunk_text=chunk.chunk_text,
            similarity_score=1.0 - float(cosine_distance),
        )
        for chunk, filename, cosine_distance in rows
    }
    return [by_id[item] for item in chunk_ids if item in by_id]


def _lexical_search(session: Any, query: str, top_k: int = TOP_K) -> tuple[list[str], float, str]:
    terms = list(
        dict.fromkeys(
            token
            for token in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", query.casefold())
            if token not in LEXICAL_STOP_WORDS
        )
    )[:16]
    if not terms:
        return [], 0.0, ""
    lexical_query = " OR ".join(terms)
    statement = text(
        """
        SELECT c.chunk_id
        FROM paper_chunks AS c
        JOIN papers AS p ON p.document_id = c.document_id
        WHERE to_tsvector(
                  'simple', c.chunk_text || ' ' || COALESCE(p.title, '') || ' '
                  || p.source_filename
              )
              @@ websearch_to_tsquery('simple', :query)
        ORDER BY ts_rank_cd(
            to_tsvector(
                'simple', c.chunk_text || ' ' || COALESCE(p.title, '') || ' '
                || p.source_filename
            ),
            websearch_to_tsquery('simple', :query)
        ) DESC, c.chunk_id
        LIMIT :top_k
        """
    )
    started = monotonic()
    rows = session.execute(statement, {"query": lexical_query, "top_k": top_k}).scalars().all()
    return list(rows), (monotonic() - started) * 1000, lexical_query


def _rrf_scores(rankings: list[list[str]], k: int) -> dict[str, float]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        seen: set[str] = set()
        for rank, chunk_id in enumerate(ranking, 1):
            if chunk_id in seen:
                continue
            seen.add(chunk_id)
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    return scores


def _plan_nodes(node: dict[str, Any]) -> list[dict[str, str]]:
    found = [
        {"node_type": str(node.get("Node Type", "")), "index_name": str(node.get("Index Name", ""))}
    ]
    for child in node.get("Plans", []):
        found.extend(_plan_nodes(child))
    return found


def _explain_plans(session: Any, vector: list[float]) -> dict[str, Any]:
    vector_literal = "[" + ",".join(format(number, ".9g") for number in vector) + "]"
    vector_plan = session.execute(
        text(
            """
            EXPLAIN (FORMAT JSON)
            SELECT c.chunk_id FROM paper_chunks AS c
            JOIN chunk_embeddings AS e ON e.chunk_id = c.chunk_id
            WHERE e.model_id = :model_id AND e.model_revision = :revision
            ORDER BY e.embedding <=> CAST(:vector AS vector)
            LIMIT 20
            """
        ),
        {"model_id": LOCAL_MODEL_ID, "revision": LOCAL_MODEL_REVISION, "vector": vector_literal},
    ).scalar_one()
    lexical_plan = session.execute(
        text(
            """
            EXPLAIN (FORMAT JSON)
            SELECT c.chunk_id FROM paper_chunks AS c
            JOIN papers AS p ON p.document_id = c.document_id
            WHERE to_tsvector(
                      'simple', c.chunk_text || ' ' || COALESCE(p.title, '') || ' '
                      || p.source_filename
                  )
                  @@ websearch_to_tsquery('simple', :query)
            LIMIT 20
            """
        ),
        {"query": "E-CARGO OR group OR role OR assignment"},
    ).scalar_one()
    return {
        "dense_nodes": _plan_nodes(vector_plan[0]["Plan"]),
        "lexical_nodes": _plan_nodes(lexical_plan[0]["Plan"]),
        "lexical_index_expected": False,
    }


def _retrieved_json(
    items: list[SemanticResult], ranking_scores: dict[str, float] | None = None
) -> list[dict[str, Any]]:
    return [
        {
            "rank": rank,
            "document_id": item.document_id,
            "chunk_id": item.chunk_id,
            "source_filename": item.source_filename,
            "page": item.pdf_page_number,
            "cosine_similarity": round(item.similarity_score, 6),
            "ranking_score": round(ranking_scores[item.chunk_id], 8)
            if ranking_scores and item.chunk_id in ranking_scores
            else None,
        }
        for rank, item in enumerate(items, 1)
    ]


def _row_metrics(query: dict[str, Any], ranked: list[SemanticResult]) -> dict[str, Any]:
    docs = set(query["relevant_document_ids"])
    chunks = set(query["relevant_chunk_ids"])
    chunk_ids = [item.chunk_id for item in ranked]
    doc_ids = [item.document_id for item in ranked]
    proxy_metrics = {
        f"chunk_recall@{cutoff}": binary_rank_metrics(chunk_ids, chunks, cutoff=cutoff)["recall"]
        for cutoff in (1, 3, 5, 10)
    }
    proxy_metrics.update(
        {
            f"document_recall@{cutoff}": (
                len(docs.intersection(doc_ids[:cutoff])) / len(docs) if docs else 0.0
            )
            for cutoff in (1, 3, 5, 10)
        }
    )
    proxy_metrics["mrr@5"] = binary_rank_metrics(chunk_ids, chunks, cutoff=5)["reciprocal_rank"]
    proxy_metrics["ndcg@5"] = binary_rank_metrics(chunk_ids, chunks, cutoff=5)["ndcg"]
    return proxy_metrics


def main() -> int:
    benchmark_path = HERE / "benchmark.jsonl"
    queries = [
        json.loads(line)
        for line in benchmark_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not queries:
        raise RuntimeError("benchmark.jsonl is empty")

    engine = create_database_engine()
    session = Session(bind=engine)
    session.execute(text("SET TRANSACTION READ ONLY"))
    database_counts = {
        "papers": session.execute(select(func.count()).select_from(AcademicDocument)).scalar_one(),
        "chunks": session.execute(select(func.count()).select_from(DocumentChunk)).scalar_one(),
        "pinned_embeddings": session.execute(
            select(func.count())
            .select_from(ChunkEmbedding)
            .where(
                ChunkEmbedding.model_id == LOCAL_MODEL_ID,
                ChunkEmbedding.model_revision == LOCAL_MODEL_REVISION,
            )
        ).scalar_one(),
    }
    ordered_ids = (
        session.execute(select(DocumentChunk.chunk_id).order_by(DocumentChunk.chunk_id))
        .scalars()
        .all()
    )
    fingerprint = hashlib.md5(
        "\n".join(ordered_ids).encode("utf-8"), usedforsecurity=False
    ).hexdigest()
    expected_chunk_ids = sorted({item for query in queries for item in query["relevant_chunk_ids"]})
    found_chunk_ids = (
        session.scalars(
            select(DocumentChunk.chunk_id).where(DocumentChunk.chunk_id.in_(expected_chunk_ids))
        ).all()
        if expected_chunk_ids
        else []
    )
    encoder = get_local_encoder()
    selector = EvidenceSelector()
    records: list[dict[str, Any]] = []
    latency_by_strategy: dict[str, list[float]] = {name: [] for name in STRATEGIES}
    baseline_vector: list[float] | None = None

    for query in queries:
        started = monotonic()
        vector = _embed(encoder, query["question"])
        embed_ms = (monotonic() - started) * 1000
        started = monotonic()
        dense = _dense_search(session, vector)
        dense_ms = (monotonic() - started) * 1000
        dense_ids = [item.chunk_id for item in dense]
        result_by_id = {item.chunk_id: item for item in dense}
        expanded_query = expand_domain_query(query["question"])
        expanded_embedding_ms = 0.0
        expanded_search_ms = 0.0
        expanded: list[SemanticResult] = []
        if expanded_query != query["question"]:
            started = monotonic()
            expanded_vector = _embed(encoder, expanded_query)
            expanded_embedding_ms = (monotonic() - started) * 1000
            started = monotonic()
            expanded = _dense_search(session, expanded_vector)
            expanded_search_ms = (monotonic() - started) * 1000
            result_by_id.update({item.chunk_id: item for item in expanded})
        lexical_ids, lexical_ms, lexical_query = _lexical_search(session, query["question"])
        lexical_only = [item for item in lexical_ids if item not in result_by_id]
        if lexical_only:
            extra = _cosine_for_ids(session, vector, lexical_only)
            result_by_id.update({item.chunk_id: item for item in extra})

        intent = classify_intent(query["question"])
        rows: dict[str, dict[str, Any]] = {}
        timings = {
            "dense": embed_ms + dense_ms,
            "domain_expanded_rrf60": embed_ms
            + dense_ms
            + expanded_embedding_ms
            + expanded_search_ms,
            "dense_phrase": embed_ms + dense_ms,
            "hybrid_rrf20": embed_ms + dense_ms + lexical_ms,
            "hybrid_rrf60": embed_ms + dense_ms + lexical_ms,
            "hybrid_rrf100": embed_ms + dense_ms + lexical_ms,
            "hybrid_phrase": embed_ms + dense_ms + lexical_ms,
            "intent_hybrid_phrase_diverse": embed_ms
            + dense_ms
            + lexical_ms
            + expanded_embedding_ms
            + expanded_search_ms,
        }
        rankings_by_strategy: dict[str, tuple[list[str], dict[str, float]]] = {}
        rankings_by_strategy["dense"] = (
            dense_ids,
            {item.chunk_id: item.similarity_score for item in dense},
        )
        rankings_by_strategy["domain_expanded_rrf60"] = (
            reciprocal_rank_fusion([dense_ids, [item.chunk_id for item in expanded]], k=60)
            if expanded
            else dense_ids,
            {},
        )
        phrase_scores = {
            item.chunk_id: phrase_match_score(query["question"], item.chunk_text) for item in dense
        }
        dense_phrase_ids = sorted(
            dense_ids,
            key=lambda identifier: (
                result_by_id[identifier].similarity_score
                + 0.035 * phrase_scores.get(identifier, 0.0),
                result_by_id[identifier].similarity_score,
            ),
            reverse=True,
        )
        rankings_by_strategy["dense_phrase"] = (
            dense_phrase_ids,
            {
                item.chunk_id: item.similarity_score + 0.035 * phrase_scores[item.chunk_id]
                for item in dense
            },
        )
        for k, name in zip(
            RRF_K_VALUES, ("hybrid_rrf20", "hybrid_rrf60", "hybrid_rrf100"), strict=True
        ):
            scores = _rrf_scores([dense_ids, lexical_ids], k)
            ranked = sorted(scores, key=lambda identifier: (-scores[identifier], identifier))
            rankings_by_strategy[name] = (ranked, scores)
        scores = _rrf_scores([dense_ids, lexical_ids], 60)
        hybrid_phrase_ids = sorted(
            scores,
            key=lambda identifier: (
                scores[identifier]
                + 0.004
                * phrase_match_score(query["question"], result_by_id[identifier].chunk_text),
                scores[identifier],
            ),
            reverse=True,
        )
        rankings_by_strategy["hybrid_phrase"] = (
            hybrid_phrase_ids,
            {
                identifier: scores[identifier]
                + 0.004 * phrase_match_score(query["question"], result_by_id[identifier].chunk_text)
                for identifier in scores
            },
        )
        intent_rankings = [dense_ids, lexical_ids]
        if expanded:
            intent_rankings.append([item.chunk_id for item in expanded])
        intent_scores = _rrf_scores(intent_rankings, 60)
        intent_ids = sorted(
            intent_scores,
            key=lambda identifier: (
                intent_scores[identifier]
                + 0.004
                * phrase_match_score(query["question"], result_by_id[identifier].chunk_text),
                intent_scores[identifier],
            ),
            reverse=True,
        )
        if intent.name in {"comparison", "publication"}:
            sources = {
                identifier: result_by_id[identifier].document_id for identifier in intent_ids
            }
            intent_ids = diversify_by_source(intent_ids, sources)
        rankings_by_strategy["intent_hybrid_phrase_diverse"] = (
            intent_ids,
            {
                identifier: intent_scores[identifier]
                + 0.004 * phrase_match_score(query["question"], result_by_id[identifier].chunk_text)
                for identifier in intent_scores
            },
        )

        for name in STRATEGIES:
            identifiers, scores = rankings_by_strategy[name]
            ranked = [result_by_id[item] for item in identifiers if item in result_by_id][:TOP_K]
            selected = selector.evaluate(ranked).evidence
            query_metrics = _row_metrics(query, ranked)
            rows[name] = {
                "latency_ms": round(timings[name], 2),
                "candidate_count": len(ranked),
                "retrieved": _retrieved_json(ranked, scores),
                "selected_evidence_count": len(selected),
                "selected_relevant_document_ids": sorted(
                    {item.document_id for item in selected}.intersection(
                        query["relevant_document_ids"]
                    )
                ),
                "proxy_metrics": query_metrics,
            }
            latency_by_strategy[name].append(timings[name])

        if baseline_vector is None:
            baseline_vector = vector
        records.append(
            {
                "question_id": query["question_id"],
                "question": query["question"],
                "category": query["category"],
                "ground_truth_status": query["ground_truth_status"],
                "relevant_document_ids": query["relevant_document_ids"],
                "relevant_chunk_ids": query["relevant_chunk_ids"],
                "intent": {"name": intent.name, "confidence": intent.confidence},
                "expanded_query_changed": expanded_query != query["question"],
                "lexical": {
                    "query": lexical_query,
                    "hit_count": len(lexical_ids),
                    "top_chunk_ids": lexical_ids[:10],
                },
                "stage_latency_ms": {
                    "query_embedding": round(embed_ms, 2),
                    "dense_database_search": round(dense_ms, 2),
                    "lexical_search": round(lexical_ms, 2),
                    "expanded_query_embedding": round(expanded_embedding_ms, 2),
                    "expanded_dense_search": round(expanded_search_ms, 2),
                },
                "strategy_results": rows,
            }
        )

    assert baseline_vector is not None
    plan_summary = _explain_plans(session, baseline_vector)
    session.rollback()
    session.close()
    engine.dispose()

    strategies_summary: dict[str, Any] = {}
    for name in STRATEGIES:
        subset = [record for record in records if record["relevant_document_ids"]]
        strategy_summary: dict[str, Any] = {
            "latency_ms_p50": round(statistics.median(latency_by_strategy[name]), 2),
            "latency_ms_p95": round(
                sorted(latency_by_strategy[name])[math.ceil(0.95 * len(records)) - 1], 2
            ),
            "human_verified_query_count": 0,
            "formal_metrics": None,
            "provisional_proxy_query_count": len(subset),
            "unsupported_query_count": len(records) - len(subset),
        }
        for metric in records[0]["strategy_results"][name]["proxy_metrics"]:
            strategy_summary["provisional_" + metric] = round(
                statistics.mean(
                    record["strategy_results"][name]["proxy_metrics"][metric] for record in subset
                ),
                4,
            )
        strategies_summary[name] = strategy_summary

    output = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "git_revision": (
            json.loads((HERE / "baseline_config.json").read_text(encoding="utf-8")).get(
                "git_revision"
            )
        ),
        "dataset": {
            **database_counts,
            "chunk_id_fingerprint": fingerprint,
            "fingerprint_algorithm": (
                "MD5 of newline-joined, lexicographically sorted paper_chunks.chunk_id values"
            ),
            "expected_fingerprint": "43a22186b20384ec732d563bb166add5",
            "fingerprint_matches_baseline": fingerprint == "43a22186b20384ec732d563bb166add5",
            "legacy_fingerprint_unverified": "0673d7315c9a4c4dd0f2e508a3e0d640",
            "legacy_fingerprint_algorithm": "not recorded; not directly comparable",
            "benchmark_expected_chunk_ids": len(expected_chunk_ids),
            "benchmark_expected_chunk_ids_found": len(found_chunk_ids),
            "benchmark_expected_chunk_ids_missing": sorted(
                set(expected_chunk_ids) - set(found_chunk_ids)
            ),
        },
        "embedding_model": {
            "id": LOCAL_MODEL_ID,
            "revision": LOCAL_MODEL_REVISION,
            "dimension": 384,
        },
        "retrieval": {
            "top_k": TOP_K,
            "full_text_backend": (
                "PostgreSQL simple-config websearch_to_tsquery over sanitized OR terms; "
                "query-time expression, no DDL/index change"
            ),
            "plan_summary": plan_summary,
            "intents_are_experimental": True,
        },
        "label_policy": {
            "human_verified_count": 0,
            "formal_metrics": None,
            "provisional_proxy_metrics_count": sum(
                bool(item["relevant_document_ids"]) for item in queries
            ),
            "note": (
                "All current relevance labels are automatically proposed. "
                "Proxy metrics are not formal quality claims."
            ),
        },
        "strategy_summary": strategies_summary,
        "queries": records,
    }
    result_path = HERE / "baseline_retrieval.json"
    result_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    with (HERE / "baseline_retrieval.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=(
                "question_id",
                "category",
                "ground_truth_status",
                "strategy",
                "latency_ms",
                "chunk_recall@1",
                "chunk_recall@3",
                "chunk_recall@5",
                "chunk_recall@10",
                "document_recall@1",
                "document_recall@3",
                "document_recall@5",
                "document_recall@10",
                "mrr@5",
                "ndcg@5",
                "top1_document_id",
                "top1_chunk_id",
                "top1_cosine_similarity",
            ),
        )
        writer.writeheader()
        for record in records:
            for strategy in STRATEGIES:
                result = record["strategy_results"][strategy]
                first = result["retrieved"][0] if result["retrieved"] else {}
                writer.writerow(
                    {
                        "question_id": record["question_id"],
                        "category": record["category"],
                        "ground_truth_status": record["ground_truth_status"],
                        "strategy": strategy,
                        "latency_ms": result["latency_ms"],
                        **result["proxy_metrics"],
                        "top1_document_id": first.get("document_id"),
                        "top1_chunk_id": first.get("chunk_id"),
                        "top1_cosine_similarity": first.get("cosine_similarity"),
                    }
                )

    with (HERE / "benchmark_annotation_queue.csv").open(
        "w", newline="", encoding="utf-8-sig"
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=(
                "question_id",
                "question",
                "category",
                "proposed_document_ids",
                "proposed_chunk_ids",
                "proposed_label_status",
                "sufficient_evidence",
                "required_claims",
                "reviewer_notes",
            ),
        )
        writer.writeheader()
        for query in queries:
            writer.writerow(
                {
                    "question_id": query["question_id"],
                    "question": query["question"],
                    "category": query["category"],
                    "proposed_document_ids": ";".join(query["relevant_document_ids"]),
                    "proposed_chunk_ids": ";".join(query["relevant_chunk_ids"]),
                    "proposed_label_status": query["ground_truth_status"],
                    "sufficient_evidence": ""
                    if query["sufficient_evidence"] is None
                    else query["sufficient_evidence"],
                    "required_claims": "",
                    "reviewer_notes": "",
                }
            )

    baseline = strategies_summary["dense"]
    report_lines = [
        "# Dense Retrieval Baseline",
        "",
        f"Run: {output['generated_at_utc']}",
        f"Git revision: `{output['git_revision']}`",
        (
            f"Corpus counts (read-only): {database_counts['papers']} papers, "
            f"{database_counts['chunks']} chunks, "
            f"{database_counts['pinned_embeddings']} pinned embeddings."
        ),
        (
            f"Canonical chunk ID fingerprint: `{fingerprint}` "
            "(MD5 over sorted chunk IDs joined by newline). "
            f"The earlier hash `{output['dataset']['legacy_fingerprint_unverified']}` "
            "has no recorded algorithm and is not comparable."
        ),
        (
            "Benchmark target chunks present in the corpus: "
            f"{len(found_chunk_ids)}/{len(expected_chunk_ids)}."
        ),
        (
            f"Embedding: `{LOCAL_MODEL_ID}@{LOCAL_MODEL_REVISION}`, 384 dimensions; "
            f"dense candidate depth {TOP_K}."
        ),
        "",
        "## Dense baseline (provisional proxy only)",
        "",
        (
            f"- Document recall@1/3/5/10: "
            f"{baseline['provisional_document_recall@1']:.3f} / "
            f"{baseline['provisional_document_recall@3']:.3f} / "
            f"{baseline['provisional_document_recall@5']:.3f} / "
            f"{baseline['provisional_document_recall@10']:.3f}"
        ),
        (
            f"- Chunk recall@1/3/5/10: "
            f"{baseline['provisional_chunk_recall@1']:.3f} / "
            f"{baseline['provisional_chunk_recall@3']:.3f} / "
            f"{baseline['provisional_chunk_recall@5']:.3f} / "
            f"{baseline['provisional_chunk_recall@10']:.3f}"
        ),
        (
            f"- MRR@5: {baseline['provisional_mrr@5']:.3f}; "
            f"nDCG@5: {baseline['provisional_ndcg@5']:.3f}"
        ),
        (
            f"- Retrieval-only latency p50/p95: "
            f"{baseline['latency_ms_p50']:.1f}/{baseline['latency_ms_p95']:.1f} ms."
        ),
        (
            "- Human-verified relevance labels: 0. Formal metrics are therefore null; "
            "recall/MRR/nDCG values are exploratory proxies over proposed labels."
        ),
        (
            "- Unsupported questions are excluded from relevance recall. Their retrieved "
            "evidence remains for human review, not a false-abstention score."
        ),
        "",
        "## Candidate comparison",
        "",
        (
            "See `baseline_retrieval.json` and `.csv` for rankings, scores, stage timings, "
            "and candidate summaries. The ranking candidates are experimental; this run "
            "does not change the live retrieval path."
        ),
        "",
        "## Index-plan observations",
        "",
        "```json",
        json.dumps(plan_summary, indent=2),
        "```",
        "",
        "No schema/index changes or writes were made. The benchmark transaction was read-only.",
    ]
    (HERE / "baseline_report.md").write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "output": str(result_path),
                "dataset": output["dataset"],
                "summary": strategies_summary,
                "plan_summary": plan_summary,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
