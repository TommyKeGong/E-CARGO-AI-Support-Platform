# V2: equal-size segmentation gate before asking questions

This study considers **where to split**, not what documents to approve or add. Two
independent AI-assisted editors used the [frozen protocol](PROTOCOL.md) and
the same six independently licensed paper editions. They examined mechanical
candidates from 384 existing authorized passages, independently judged complete
English sentences, and intersected their judgments without changing labels.
Neither editor had access to the later trial questions. This is not human expert
validation, a release of the text, or evidence for either chunking method.

| Qualifying source | Original parent passages | Distinct pages | Characters in each arm |
| --- | ---: | ---: | ---: |
| Adaptive Group Role Assignment | 17 | 11 | 8,073 |
| Privacy | 8 | 7 | 4,202 |
| Maintenance | 12 | 7 | 5,420 |
| **Total tested bank per arm** | **37** | | **17,695** |

The geometry screens were locked before a question set existed. Of 51 mechanical
candidates, 42 passed both reviewers. Five accepted training-paper passages were
not used because they failed the declared per-source minimum of eight; the other
two papers had no qualifying split. Every included parent supplies exactly two
children in each alternative. Thus each alternative has 74 chunks, with precisely
the same characters, source distribution and page/edition provenance; across the
two alternatives there are 148 rows, not 148 independent samples. The joint
report records the exclusions and the separate first/second reviewer totals.

- [Original prescreen](prescreen.json), [first review](feasibility-review.json),
  [independent second decisions](independent/decisions-frozen.json),
  [two-review intersection](independent/joint-report.json).
- [Question-author input](independent/joint-parents-blind.json) contains only the
  original parent IDs/metadata. It contains no cut positions, variants, questions,
  text, rankings or answer keys. Only the separately authorized local documents can
  reconstruct exact text.
- [Paired coordinates](independent/joint-children-metadata.json) are for the
  experimental retrieval runner, not question authors. Eligible excerpts in
  this research do **not** authorize any commercial host to receive them.
- For a read-only diagnostic, use the historical isolated extraction environment
  and run `PYTHONHASHSEED=0 PYTHONPATH=backend:. ../.venv/bin/python -B evaluation/mcp_partition_feasibility/scan.py`.
  Do **not** run its original `--output` capture mode on a reference checkout: that
  flag regenerates the prescreen into the script directory. Run it only on a
  disposable reproduction copy if you need a file. Preserve all original hashes.
  The separately preserved system-Python diagnostic held one source because optional
  font dependencies changed its extracted characters. The corrected historical
  environment fully verified all 384 original exact spans; see the [strict
  extraction check](../mcp_source_reconstruction_profile/README.md).

The selection gate passed. It is the prerequisite for, **not the result of**, a
later fixed-budget retrieval test. Do not claim that different cuts improved
accuracy from the counts above.
