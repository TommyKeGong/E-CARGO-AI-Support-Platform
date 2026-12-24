# NT1 question-author freeze

A single AI question author drafted 24 independent English questions using
only the six previously identified public bibliography titles and general
natural researcher-question styles, without reading new threshold/candidate
implementation, new retrieval results, index, or article excerpts for this
task. This author is familiar with the six research topics from previous
work, so this is a new question-family draft, not a new-source blind holdout.
No internet query or model endpoint was used.

Six questions in each **draft intent** category: plausible source-domain
question, clearly other-domain scholarly question, missing referent in
a fresh conversation, and in-domain specific claim that may or may not
be supported. These are not expert labels or predefined answers. In
particular the final class must not be presumed absent. Source adjudication
is separate and must determine support on exact verified source material
and eligible bank before retrieval outcomes are examined. No DOI, ISBN,
formula, confidential data or external user examples included. Question
order interleaves the four categories.

query-only.jsonl contains only ID and original question for the runner;
query-freeze.jsonl also carries author expectations, optional public
bibliographic alias and drafting intent, to be withheld from retrieval
and independent reviewers where blind assessment requires it. Neither file
is a result or source-content grant. Freeze hashes must be verified before
scoring. No ranks, response labels or optimized thresholds were observed.
