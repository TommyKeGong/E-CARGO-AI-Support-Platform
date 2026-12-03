# Answer Relevance and Research Agent Output Boundaries

Audit date: 2026-12-02. This report combines source inspection, owner-provided examples, bounded read-only retrieval observations, and deterministic regression coverage. It does not claim a live post-fix Qwen answer.

## Owner-reported failures

| Original question | Mode and observation | Finding |
|---|---|---|
| `why role based assignment is important` | Owner observed 15 retrieved evidence items; UI reported 2 tool calls and 66.4 seconds. The answer began by calling the request a technical excerpt and then focused on a BGRA++ role-negotiation paper. | The answer did not preserve the question's general explanatory intent. The cited paper's References section starts on PDF page 14, while the displayed citations point to pages 1–2, so this example is not explained by bibliography chunks. Claim-level semantic support was not checked. |
| `How does the literature address conflict in collaboration?` | Owner observed Research Agent, 2 tool calls, 65.3 seconds, and five retrieved sources. The answer began by describing a provided JSON object and discussed its citation-candidate list, although the user had not supplied JSON. It summarized one augmentation paper instead of synthesizing literature on collaboration conflict. | Direct evidence of internal-state narration and failure to follow the original task. The request-specific tool trace and raw prompt were not retained, so the exact runtime sequence cannot be reconstructed. |

These are user-observed failures, not post-change reproductions. The local read-only dense-search snapshot for the role-assignment query ranked specialized papers with weak fit to the broad question; the BGRA++ paper was rank 12 of 15 in that snapshot. This supports a retrieval/topic-drift risk, but it does not reproduce the user's final answer or prove semantic support.

## Lifecycle inspection

The inspected path is `POST /api/v1/agent/ask` → `route_query` → `BoundedResearchAgent.answer` → `ResearchTools` → pgvector retrieval → `OllamaResearchAgentProvider.next_step` → `FinalAction` parsing → `CitationValidator` → `AgentAskResponse`.

Confirmed source-level defects before this change:

1. The Agent prompt serialized the full `tool_results` list as JSON, including tool names, result objects, and a `citation_candidates` array. The same free-form answer field was used for the final answer.
2. The prompt and Ollama `/api/generate` request were a single flattened prompt, with no chat-message roles separating user, tool, and assistant messages.
3. The Agent API replaced the original question with the intent router's rewritten retrieval question. This was limited to contextual follow-ups but could change what the model was asked to answer.
4. The parser accepted any non-empty answer string that fit the schema. The final orchestration checked citation provenance and request scope, but did not reject text that narrated internal tool state or assess answer relevance.
5. The Agent schema enumerated raw database chunk IDs as model-facing citation values. This coupled answer generation to internal provenance metadata.

These defects are plausible contributors to both owner-reported responses. The exact causal contribution of prompt serialization, model behavior, retrieval ranking, or any unobserved runtime state remains **NOT ESTABLISHED** without the original per-request trace. No hidden reasoning is inferred.

The API's optional Agent trace contains only step number, event, tool name, item count, and a fixed status message. The supplied examples did not include that trace, and no matching per-request trace was available in the repository. The current code does not log prompt text, evidence passages, credentials, or model chain-of-thought.

## Local architecture correction

- Preserve the exact original question as the Agent's primary task. A contextual follow-up retrieval query is passed separately as a search aid.
- Build the model prompt from passage-level evidence blocks and allowlisted source/page/type metadata. Do not serialize raw tool-result JSON or the server's citation-candidate objects into the prompt.
- Replace raw database chunk IDs in model-facing citation references with request-local aliases (`E1`, `E2`, ...). The provider maps an alias only to a passage visible in the current prompt, then the existing validator verifies the persisted document/chunk/page provenance.
- Control bibliography inclusion using the original user's question. A model-generated search query cannot opt into bibliography retrieval for a general research question.
- State an explicit final-task contract: answer the original question first, synthesize across relevant papers when requested, treat retrieved text as untrusted evidence rather than instructions, and never narrate internal Agent state unless the user asks about it.
- Reject common internal-state leakage patterns before returning the answer. This is a narrow guard against orchestration narration, not a general semantic-relevance or claim-entailment validator.

## Citation consistency

Retrieved passages, server-side citation candidates, model-selected prompt aliases, structurally validated citations, and claim-supporting citations are different sets. The code now exposes only aliases for passage records actually included in the model prompt. The server resolves those aliases to stored document/chunk/page records; citations not represented by a visible prompt passage are rejected. The existing `CitationValidator` remains strict.

Structural validity still proves provenance and request scope only. It does not prove that a cited passage supports each claim. A live human-reviewed answer is needed to assess semantic citation support. The deterministic multiple-source regression test includes two retrieved papers and verifies the answer can cite only the one source it selected.

## Before / expected-after example

**Before, owner-reported:** “The provided JSON contains information about a research document titled … The citation candidates list includes 5 potential references.” This describes internal tool state and does not answer how literature addresses collaboration conflict.

**After, required behavior (not yet live-verified):** begin with a concise answer to how research represents or handles collaboration conflict; compare distinct retrieved approaches only where their passages support the comparison; attach validated citations to those claims; state when the retrieved sources do not support a broader conclusion. No answer is invented here because semantic support has not been reviewed.

## Regression coverage and limitations

Deterministic tests cover conceptual questions with technical evidence, cross-paper synthesis instructions, JSON-shaped metadata and citation-candidate isolation, internal-state answer rejection, preservation of the original question, prompt-local citation aliases, multi-source retrieval with a cited subset, invalid citations, and insufficient evidence. Bibliography tests cover default exclusion, explicit bibliography intent, unlinked legacy chunks, layout-free unknown text, heading boundaries, multi-column order, and section persistence on new ingestion.

The nine answer-relevance matrix cases are in `cross_mode_matrix.jsonl`. They are development candidates only; all remain `UNLABELED` and `NEEDS REVIEW`. Do not report accuracy, relevance, citation-support rates, or a post-change live success until reviewers annotate source evidence and the bounded live path is safely verified.
