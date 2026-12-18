# Research Copilot: short-term chat memory

Status on 2026-12-18: released to the existing protected E-CARGO test site.
This note records the release separately from the GitHub source baseline.

## What changed

- Literature Q&A and Research Agent share a bounded topic context within the
  current chat. Previously cited turns can guide a short follow-up even when
  the user changes modes. The current question or an explicit topic correction
  takes precedence.
- New chats start without that context. Prior answers are not evidence for a
  new answer: the app retrieves again and checks citations against evidence
  from that request. A failed or uncited reply is not promoted to a known topic.
- This release does not include automatic mode selection or changes to
  Solution Advisor.

## Verification

- Offline replay: 20 of 20 synthetic cases passed through the application
  request path with the chat-history projection. This did not run Qwen.
- Local isolation: 3 of 3 checks used the existing Qwen3:4B model. They covered
  a named question, a short follow-up across the two modes, and a correction
  that changed the topic. Citations were checked against each turn's synthetic
  source rather than the prior answer.
- Protected test site: the new frontend and backend were active. In a
  signed-in browser, "What is E-CARGO?" returned a cited Qwen answer and
  navigation from Research Copilot to Solution Advisor and back worked. A
  second, cross-mode live question was not run; that behavior was verified
  locally, not through the live site.

## Source review

This branch records progress only. The released feature was applied to the
previously deployed baseline, which has local changes not present in public
main. The release source diff did not apply cleanly to the public review base:
its backend route and clarification code and frontend types differ. No
deployed files were copied wholesale into GitHub. A source sync needs a
reviewed port of the dependent changes and fresh regression tests on the
public baseline.
