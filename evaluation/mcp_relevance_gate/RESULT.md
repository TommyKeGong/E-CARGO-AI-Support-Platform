# NT1: hard relevance filtering discarded supported academic questions

**Decision: reject the fixed empty-result gate; keep existing retrieval unchanged.**
Its useful suppression of unrelated results came at a material cost: it newly
withheld results for 4 of 6 independently supportable questions. We did not
adjust the cutoff after the result. This does not mean sending irrelevant
passages to a host is good; it means this particular gate is not an adequate
test of whether to return evidence.

Twenty-four new English, non-formula questions came from one AI author using
bibliographic titles, not passages or rankings. It had previous familiarity
with the six topics. The new families are not a new-corpus or end-user sample.
A second AI reviewer received only the 24 questions in a separately permuted
anonymous order, without categories, classifier score, ranking, or question
author's proposed interpretation. It reviewed the 384 allowed local excerpts
in six fixed scholarly editions before any actual run. It supplied 33
edition/page/excerpt references and original reasons. A relevant question
was assessed as full, partial or no support located in those passages.
The last label does not mean the statement is false or absent from the
entire published paper. These are reasoned source judgments, not expert gold.

## Frozen paired comparison

The reference was the existing model-free BM25 EvidenceService (unchanged
ranking, maximum five returned passages). The candidate retained the whole
ordered list only if at least one entry met the [fixed rule](../mcp_no_hit_threshold/PROTOCOL.md);
otherwise it returned nothing. Same query, same reader, same exact authorized
corpus, no additional retrieval or generated response. The runner never
read labels and used no native database or real AI host on this run. Two
independent executions produced exactly the same metadata-only raw bytes
(SHA-256 `057d75d4b136fa2665a242ff5411c196ecf091b4e1e8b732e7c3971bf6ff1a50`):
repeatability of 24 questions, not 48 independent questions. All 24 completed
without exception in each run.

| Independent judgment | N | Original returned results | Candidate returned results | Newly emptied |
|---|---:|---:|---:|---:|
| Relevant, complete support exists in the pool | 6 | 6 | 2 | 4 |
| Relevant, partial support only | 3 | 3 | 0 | 3 |
| Relevant, specific requested information not located | 3 | 3 | 0 | 3 |
| Plainly unrelated when asked standalone | 6 | 6 | 0 | 6 |
| Missing referent in a new conversation | 6 | 6 | 0 | 6 |
| **All** | **24** | **24** | **2** | **22** |

The original pipeline returned five for every question; a nonempty baseline
does not itself indicate useful evidence. Both of the candidate's two retained
lists were byte-for-byte the original five in their original order. Suppression
of unrelated and missing-referent results passed the predeclared 50% reduction
thresholds (6/6 each). But the predeclared primary constraint was **zero**
newly withheld lists among truly related questions with full pool support.
Observed **4/6** fails. All three partially supported questions were also
suppressed: they could have warranted a bounded explanation or clarification
rather than a blank list.

One practical example was NT09 on training expense when different construction
employees learn at different rates: the original Top5 included one exact
reviewer-nominated passage on physical page 2, and the candidate discarded it.
Across the six fully supported questions, a nominated passage occurred in only
two original lists and one retained list. Across all 12 relevant questions,
this changed from 4 to 1. This supplementary identity comparison matches
exact excerpt ID, hash and physical page, and is not exhaustive semantic
coverage or a proof that all baseline passages were helpful. In particular
not all four newly empty fully supported questions contained the nominated
passage in the original five.

**Product implication:** do not make the service produce canned refusals
or treat lexical overlap, an empty list or a nonempty list as a judgment of
truth. A compatible host can ask which earlier topic a bare follow-up refers
to, use exact fetched evidence, or explain what the sources establish and
what is still missing. Actual commercial-host conversation, any alternative
policy and generated answers were not tested here. No deployment, default
change or new release permission resulted.

## Reproduce scores (no corpus, database, model, network, or packages needed)

From a checkout, give the scorer a **new** output path:

```sh
python -I -B evaluation/mcp_relevance_gate/score.py \
  --first evaluation/mcp_no_hit_threshold/ranking-first.json \
  --replay evaluation/mcp_no_hit_threshold/ranking-replay.json \
  --out /tmp/nt1-independent-score-new.json
```

The score file SHA-256 is
`656b537d9a92597e5d0d066ae79a938f27d9ec96468fc8100b9650fd30e5dedc`.
It checks the input byte hashes, strict question identities and blind
crosswalk, zero model/host calls, unchanged candidate shape/order, separately
flags execution errors, and reports both the independently reviewed strata
and the question-author's design groups. No original passage text is involved.
It reads existing results; it does not repeat retrieval. The [actual runner](../mcp_no_hit_threshold/README.md)
requires the independently approved exact local source versions. Do not upload
those sources or inherit permission for any external recipient.
