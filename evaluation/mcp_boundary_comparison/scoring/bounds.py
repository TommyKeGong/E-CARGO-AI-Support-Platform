"""Strict, metadata-only source-coordinate metric; not an answer quality judge."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import pairwise

HEX = re.compile(r"^[0-9a-f]{64}$")
PageKey = tuple[str, str, int, str]


@dataclass(frozen=True)
class Span:
    id: str
    paper: str
    edition: str
    page: int
    page_sha256: str
    start: int
    end: int
    char_cost: int

    def __post_init__(self):
        if (
            not self.id
            or not self.paper
            or not HEX.fullmatch(self.edition)
            or not HEX.fullmatch(self.page_sha256)
            or type(self.page) is not int
            or self.page < 1
            or type(self.start) is not int
            or type(self.end) is not int
            or self.start < 0
            or self.end <= self.start
            or type(self.char_cost) is not int
            or self.char_cost < self.end - self.start
        ):
            raise ValueError("Invalid verified span metadata")

    @property
    def key(self) -> PageKey:
        return self.paper, self.edition, self.page, self.page_sha256


@dataclass(frozen=True)
class Group:
    id: str
    alternatives: tuple[tuple[Span, ...], ...]

    def __post_init__(self):
        if not self.id or any(not a for a in self.alternatives):
            raise ValueError("Missing group ID or empty alternative")
        if any(len({s.id for s in a}) != len(a) for a in self.alternatives):
            raise ValueError("Duplicate source reference in an alternative")


@dataclass(frozen=True)
class Question:
    id: str
    answerable: bool
    groups: tuple[Group, ...]

    def __post_init__(self):
        if (
            not self.id
            or type(self.answerable) is not bool
            or (self.answerable and not self.groups)
            or len({g.id for g in self.groups}) != len(self.groups)
            or any(bool(g.alternatives) != self.answerable for g in self.groups)
        ):
            raise ValueError("Invalid question groups or answerability")


@dataclass(frozen=True)
class Atom:
    key: PageKey
    start: int
    end: int

    @property
    def length(self):
        return self.end - self.start


def unique(spans: Iterable[Span]) -> tuple[Span, ...]:
    result = tuple(spans)
    if len({s.id for s in result}) != len(result):
        raise ValueError("Duplicate span ID")
    # The sidecar must allow exactly one canonical normalized page hash for
    # an edition/paper/page key. Never silently accept mixed normalizations.
    hashes: dict[tuple[str, str, int], str] = {}
    for span in result:
        key = span.key[:3]
        if hashes.setdefault(key, span.page_sha256) != span.page_sha256:
            raise ValueError("Conflicting canonical page hash")
    return result


class CoordinateMetric:
    """Partition required original intervals into disjoint weighted atoms.

    All endpoints from required refs and approved spans enter the partition.
    Therefore an atom is entirely covered or not; OR masks are exact unions,
    not character rounding, fuzzy passage containment or page-only matches.
    """

    def __init__(self, question: Question, bank: Iterable[Span]):
        self.q = question
        self.bank = {s.id: s for s in unique(bank)}
        refs = {s.id: s for g in question.groups for alt in g.alternatives for s in alt}
        for group in question.groups:
            for alternative in group.alternatives:
                for span in alternative:
                    if refs[span.id] != span:
                        raise ValueError("Inconsistent source reference ID")
        # Coordinate inputs for lookup and labels must share a page hash.
        # Validate even if they happen not to overlap.
        combined = [
            Span(
                f"bank:{s.id}",
                s.paper,
                s.edition,
                s.page,
                s.page_sha256,
                s.start,
                s.end,
                s.char_cost,
            )
            for s in self.bank.values()
        ]
        combined += [
            Span(
                f"ref:{s.id}",
                s.paper,
                s.edition,
                s.page,
                s.page_sha256,
                s.start,
                s.end,
                s.char_cost,
            )
            for s in refs.values()
        ]
        unique(combined)
        self.atoms = []
        by_key: dict[PageKey, list[Span]] = {}
        for ref in refs.values():
            by_key.setdefault(ref.key, []).append(ref)
        for key, required in sorted(by_key.items()):
            endpoints = {x for s in required for x in (s.start, s.end)}
            for span in self.bank.values():
                if span.key == key:
                    for ref in required:
                        lo = max(span.start, ref.start)
                        hi = min(span.end, ref.end)
                        if lo < hi:
                            endpoints.update((lo, hi))
            ordered = sorted(endpoints)
            self.atoms.extend(
                Atom(key, lo, hi)
                for lo, hi in pairwise(ordered)
                if any(s.start <= lo and hi <= s.end for s in required)
            )
        self.weights = tuple(a.length for a in self.atoms)
        self.full_mask = (1 << len(self.atoms)) - 1
        self.masks = {s.id: self.span_mask(s) for s in self.bank.values()}
        self.group_masks = tuple(
            tuple(self.union(self.span_mask(s) for s in alt) for alt in g.alternatives)
            for g in question.groups
        )
        if question.answerable and any(not any(g) or 0 in g for g in self.group_masks):
            raise ValueError("An answerable alternative lacks a coordinate interval")

    def span_mask(self, span: Span) -> int:
        return self.union(
            1 << i
            for i, atom in enumerate(self.atoms)
            if (
                atom.key == span.key
                and span.start <= atom.start
                and atom.end <= span.end
            )
        )

    @staticmethod
    def union(masks: Iterable[int]) -> int:
        result = 0
        for mask in masks:
            result |= mask
        return result

    def mask_for_ids(self, ids: Iterable[str]) -> int:
        ids = tuple(ids)
        if len(ids) != len(set(ids)) or set(ids) - self.bank.keys():
            raise ValueError("Repeated or unapproved span ID")
        return self.union(self.masks[i] for i in ids)

    def length(self, mask: int) -> int:
        total = 0
        while mask:
            lsb = mask & -mask
            total += self.weights[lsb.bit_length() - 1]
            mask ^= lsb
        return total

    def group_hit_count(self, mask: int) -> int:
        return sum(
            any(mask & target == target for target in alternatives)
            for alternatives in self.group_masks
        )

    def complete(self, mask: int) -> bool:
        return self.q.answerable and self.group_hit_count(mask) == len(self.q.groups)

    def coverage(self, mask: int) -> dict:
        if not self.q.answerable:
            return {
                "complete_groups": None,
                "complete_question": None,
                "unique_char_coverage": None,
                "mean_best_alternative_char_coverage": None,
                "groups": [],
            }
        rows = []
        for group, alternatives in zip(self.q.groups, self.group_masks):
            counts = [
                {
                    "source_interval_ids": [ref.id for ref in referenced],
                    "covered": self.length(mask & a),
                    "required": self.length(a),
                }
                for a, referenced in zip(alternatives, group.alternatives)
            ]
            best = max(counts, key=lambda c: c["covered"] / c["required"])
            rows.append(
                {
                    "group": group.id,
                    "complete": any(c["covered"] == c["required"] for c in counts),
                    "alternatives": counts,
                    "best_alternative_char_fraction": best["covered"]
                    / best["required"],
                }
            )
        total_required = self.length(self.full_mask)
        return {
            "complete_groups": self.group_hit_count(mask),
            "complete_question": self.complete(mask),
            "unique_required_chars": total_required,
            "unique_covered_chars": self.length(mask),
            "unique_char_coverage": self.length(mask) / total_required,
            # Alternative length weighting occurs within every group's
            # fraction; each group receives equal weight across groups.
            "mean_best_alternative_char_coverage": sum(
                r["best_alternative_char_fraction"] for r in rows
            )
            / len(rows),
            "groups": rows,
        }

    def feasible(
        self,
        ids: Iterable[str],
        max_count: int = 3,
        max_chars: int = 2400,
        max_nodes: int = 200_000,
    ) -> dict:
        """Decide complete coverage under count & character budgets.

        Drop noncontributing spans and dominated masks/costs exactly. A found
        witness proves feasibility; an exhaustive pruned search proves NO.
        If the explicit work limit is reached, return INDETERMINATE, never NO.
        This is an oracle over known labels, not a production selection rule.
        """
        if (
            type(max_count) is not int
            or not 0 <= max_count <= 5
            or type(max_chars) is not int
            or max_chars < 0
            or type(max_nodes) is not int
            or max_nodes < 1
        ):
            raise ValueError("Invalid oracle bounds")
        ids = tuple(ids)
        all_mask = self.mask_for_ids(ids)
        if not self.q.answerable:
            return {"status": "NOT_APPLICABLE", "nodes": 0}
        if not self.complete(all_mask):
            return {"status": "NO", "proof": "pool_missing_group", "nodes": 0}
        cheapest = {}
        for id in ids:
            mask = self.masks[id]
            cost = self.bank[id].char_cost
            if not mask or cost > max_chars:
                continue
            value = (cost, id)
            if mask not in cheapest or value < cheapest[mask]:
                cheapest[mask] = value
        items = [(id, cost, mask) for mask, (cost, id) in cheapest.items()]
        # Keep the dominance pass bounded independently of the DFS. The
        # ordinary experiment banks are smaller; a larger research bank
        # cannot silently cause unbounded quadratic precomputation.
        if len(items) > 512:
            return {
                "status": "INDETERMINATE",
                "proof": "unique_mask_limit",
                "nodes": 0,
                "contributing_candidates": len(items),
            }
        # Superset at <= cost can replace a dominated mask. If both were
        # present in a witness, just remove the subset. No optimal solution
        # is lost even under the upper count bound.
        items = [
            (i, c, m)
            for i, c, m in items
            if not any(i != j and d <= c and m & n == m for j, d, n in items)
        ]
        items.sort(key=lambda s: (-self.length(s[2]), s[1], s[0]))
        suffix = [0] * (len(items) + 1)
        for i in range(len(items) - 1, -1, -1):
            suffix[i] = suffix[i + 1] | items[i][2]
        proven = {"status": "NO", "proof": "exhaustive_pruned_search"}
        nodes = 0
        steps = 0

        class Limit(Exception):
            pass

        def spend():
            nonlocal steps
            if steps >= max_nodes:
                raise Limit
            steps += 1

        def dfs(i, selected, cost, covered):
            nonlocal nodes
            spend()
            nodes += 1
            if self.complete(covered):
                return selected
            if (
                len(selected) == max_count
                or i == len(items)
                or not self.complete(covered | suffix[i])
            ):
                return None
            for k in range(i, len(items)):
                spend()
                ident, addition, mask = items[k]
                if cost + addition > max_chars or mask & covered == mask:
                    continue
                found = dfs(k + 1, (*selected, ident), cost + addition, covered | mask)
                if found:
                    return found
            return None

        try:
            witness = dfs(0, (), 0, 0)
        except Limit:
            return {
                "status": "INDETERMINATE",
                "proof": "work_limit",
                "nodes": nodes,
                "work_steps": steps,
                "contributing_candidates": len(items),
            }
        if witness:
            proven = {
                "status": "YES",
                "proof": "verified_witness",
                "witness": list(witness),
                "witness_chars": sum(self.bank[s].char_cost for s in witness),
            }
        return dict(
            proven, nodes=nodes, work_steps=steps, contributing_candidates=len(items)
        )


def rank_order_pack(
    bank: dict[str, Span],
    ranked: Iterable[str],
    max_count: int = 3,
    max_chars: int = 2400,
) -> tuple[str, ...]:
    ranked = tuple(ranked)
    if len(ranked) != len(set(ranked)) or set(ranked) - bank.keys():
        raise ValueError("Repeated or unapproved ranked ID")
    if max_count < 0 or max_chars < 0:
        raise ValueError("Invalid packing limits")
    chosen = []
    cost = 0
    for id in ranked:
        if len(chosen) >= max_count:
            break
        if cost + bank[id].char_cost <= max_chars:
            chosen.append(id)
            cost += bank[id].char_cost
    return tuple(chosen)


def score(
    metric: CoordinateMetric,
    ranked: Iterable[str],
    delivered: Iterable[str],
    k: int = 5,
    max_count: int = 3,
    max_chars: int = 2400,
    max_nodes: int = 200_000,
) -> dict:
    ranked, delivered = tuple(ranked), tuple(delivered)
    if type(k) is not int or k < 1 or len(ranked) > k:
        raise ValueError("Ranking exceeds declared candidate depth")
    rank_mask = metric.mask_for_ids(ranked)
    delivered_mask = metric.mask_for_ids(delivered)
    if tuple(i for i in ranked if i in delivered) != delivered:
        raise ValueError("Delivered items not a rank-ordered subset")
    pack_chars = sum(metric.bank[i].char_cost for i in delivered)
    if len(delivered) > max_count or pack_chars > max_chars:
        raise ValueError("Delivered pack exceeds declared budget")
    predicted = rank_order_pack(metric.bank, ranked, max_count, max_chars)
    return {
        "question": metric.q.id,
        "answerable": metric.q.answerable,
        "candidate_depth": k,
        "span_budget": max_count,
        "char_budget": max_chars,
        "pool": metric.coverage(metric.mask_for_ids(metric.bank)),
        "pool_budget_feasibility": metric.feasible(
            metric.bank, max_count, max_chars, max_nodes
        ),
        "ranked_ids": list(ranked),
        "ranked": metric.coverage(rank_mask),
        "ranked_budget_feasibility": metric.feasible(
            ranked, max_count, max_chars, max_nodes
        ),
        "delivered_ids": list(delivered),
        "delivered_chars": pack_chars,
        "delivered": metric.coverage(delivered_mask),
        "rank_order_recomputed": list(predicted),
        "rank_order_agrees": predicted == delivered,
        "rank_order_coverage": metric.coverage(metric.mask_for_ids(predicted)),
    }
