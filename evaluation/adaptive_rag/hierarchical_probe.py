"""Read-only, evaluation-only same-section neighbor context probe."""

from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import create_database_engine
from app.ingestion.sections import ContentType
from app.models import DocumentChunk, DocumentSection


def probe(metrics_paths: list[Path]) -> dict[str, object]:
    seeds_by_case: dict[str, set[str]] = defaultdict(set)
    status_by_case: dict[str, str] = {}
    for path in metrics_paths:
        report = json.loads(path.read_text(encoding="utf-8"))
        for result in report.get("results", []):
            test_id = str(result.get("test_id", "unknown"))
            status_by_case[test_id] = str(result.get("status", "unknown"))
            for item in result.get("evidence_ids", []):
                if isinstance(item, dict) and isinstance(item.get("chunk_id"), str):
                    seeds_by_case[test_id].add(item["chunk_id"])

    engine = create_database_engine(os.environ["DATABASE_URL"])
    connection = engine.connect()
    transaction = connection.begin()
    connection.exec_driver_sql("SET TRANSACTION READ ONLY")
    session = Session(bind=connection)
    try:
        all_seed_ids = set().union(*seeds_by_case.values()) if seeds_by_case else set()
        seeds = session.scalars(
            select(DocumentChunk).where(DocumentChunk.chunk_id.in_(all_seed_ids))
        ).all()
        seed_by_id = {item.chunk_id: item for item in seeds}
        section_ids = {item.section_id for item in seeds if item.section_id is not None}
        sections = {
            item.section_id: item
            for item in session.scalars(
                select(DocumentSection).where(DocumentSection.section_id.in_(section_ids))
            ).all()
        }
        per_case: list[dict[str, object]] = []
        linked_seed_count = 0
        available_neighbors: set[str] = set()
        for test_id, ids in sorted(seeds_by_case.items()):
            case_seeds = [seed_by_id[item] for item in ids if item in seed_by_id]
            linked = [item for item in case_seeds if item.section_id in sections]
            linked_seed_count += len(linked)
            case_neighbors: dict[str, DocumentChunk] = {}
            for anchor in linked:
                section = sections[anchor.section_id]
                if section.content_type != ContentType.MAIN_CONTENT:
                    continue
                neighbor_indexes = {anchor.chunk_index - 1, anchor.chunk_index + 1}
                neighbors = session.scalars(
                    select(DocumentChunk).where(
                        DocumentChunk.document_id == anchor.document_id,
                        DocumentChunk.section_id == anchor.section_id,
                        DocumentChunk.chunk_index.in_(neighbor_indexes),
                    )
                ).all()
                case_neighbors.update(
                    (item.chunk_id, item) for item in neighbors if item.chunk_id not in ids
                )
            candidate_ids = set(case_neighbors)
            available_neighbors.update(candidate_ids)
            case_context = [*case_seeds, *case_neighbors.values()]
            base_chars = sum(len(item.chunk_text) for item in case_seeds)
            expanded_chars = sum(len(item.chunk_text) for item in case_context)
            per_case.append(
                {
                    "test_id": test_id,
                    "status": status_by_case[test_id],
                    "seed_chunks": len(case_seeds),
                    "section_linked_seeds": len(linked),
                    "same_section_neighbors_added": len(candidate_ids),
                    "seed_text_characters": base_chars,
                    "expanded_text_characters": expanded_chars,
                    "manual_relevance_review": "UNVERIFIED",
                }
            )
        corpus_chunk_count = session.scalar(
            select(func.count()).select_from(DocumentChunk)
        )
        linked_chunk_count = session.scalar(
            select(func.count())
            .select_from(DocumentChunk)
            .where(DocumentChunk.section_id.is_not(None))
        )
        return {
            "mode": "evaluation_only_same_section_neighbors",
            "neighbor_window": 1,
            "cross_document_expansion": False,
            "cross_section_expansion": False,
            "corpus_chunks": int(corpus_chunk_count or 0),
            "section_linked_chunks": int(linked_chunk_count or 0),
            "seed_chunks_found": len(seeds),
            "section_linked_seed_chunks": linked_seed_count,
            "unique_neighbor_chunks_available": len(available_neighbors),
            "cases": per_case,
            "metrics_status": "context-size diagnostic only; relevance is unverified",
        }
    finally:
        session.close()
        transaction.rollback()
        connection.close()
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("metrics", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps(probe(args.metrics), ensure_ascii=True, sort_keys=True))


if __name__ == "__main__":
    main()
