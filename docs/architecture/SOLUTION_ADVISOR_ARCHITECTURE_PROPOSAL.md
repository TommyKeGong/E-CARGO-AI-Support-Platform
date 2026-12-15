# Solution Advisor Architecture Proposal

**Status: target architecture; an isolated CLI prototype now covers part of the intake-to-readiness path.** See [the local MVP guide](../solution-advisor/MVP_GUIDE.md) and [synthetic smoke report](../../evaluation/solution_advisor/PHASE_3_SYNTHETIC_SMOKE_REPORT.md). The prototype is not a hosted product feature and does not implement formal mathematical formulation, optimization, solver execution, or autonomous decisions. This proposal remains the future target, not evidence that those stages exist.

## Proposed flow

```mermaid
flowchart TD
    NL[Natural-language business problem] --> UNDER[Problem understanding]
    UNDER --> ENT[Candidate entity extraction]
    ENT --> AG[Agents / participants]
    ENT --> RO[Roles / groups]
    ENT --> Q[Qualifications / capabilities]
    ENT --> OBJ[Objectives]
    ENT --> CON[Constraints and assumptions]
    AG --> DISC[Constraint Discovery Engine]
    RO --> DISC
    Q --> DISC
    OBJ --> DISC
    CON --> DISC
    DISC --> GAP[Requirement completeness and ambiguity report]
    GAP --> HUMAN[Human verification and approval]
    HUMAN --> FORM[Deterministic typed formulation builder]
    FORM --> CHECK[Schema, feasibility, and consistency checks]
    CHECK --> SOLVER[Approved solver adapter]
    SOLVER --> VERIFY[Independent solution verification]
    VERIFY --> WS[Versioned project workspace]
```

## Proposed module boundaries

1. **Problem intake:** preserve the original request, user-confirmed context, and versioned workspace state.
2. **Candidate extraction:** use the shared provider contract to propose entities and constraints in a strict schema. Each proposal includes quoted source span or user-stated provenance, confidence as a review hint (not truth), and unresolved ambiguity.
3. **Constraint Discovery Engine (first strategic priority):** compare extracted requirements against a versioned checklist for agent/role/group/capability/objective/constraint coverage. Ask targeted questions for missing units, quantifiers, exceptions, dependencies, and hard-versus-soft constraints. Do not fabricate defaults.
4. **Human approval:** track proposed, accepted, rejected, and unresolved items, reviewer, timestamp, and revision. No formulation proceeds while required critical assumptions remain unresolved.
5. **Formulation builder:** map approved typed data into a deterministic E-CARGO representation. Keep the builder independent of LLM providers and reject unsupported constructs explicitly.
6. **Validation and solver boundary:** separate syntax/schema checks, mathematical feasibility checks, solver execution, and independent post-solve verification. Record solver name/version, settings, status, and reproducible inputs. A valid JSON object is not proof that a formulation or solution is correct.
7. **Workspace and provenance:** version requirements, assumptions, review events, formulation, and solution artifact with links back to user statements and approved sources.

## Candidate data records

- `ProblemStatement`: original text, language, creation/version identifiers.
- `Agent`, `Role`, `Group`, `Capability`: stable workspace-scoped IDs, descriptions, units, source spans, and review states.
- `Objective`: direction, measure, unit, priority/weight if explicitly supplied, and provenance.
- `Constraint`: typed expression, scope, hard/soft classification, units, provenance, assumptions, reviewer state, and validation result.
- `Clarification`: missing requirement, why it matters, acceptable user response shape, and resolution link.
- `FormulationVersion`: schema version, approved inputs, deterministic builder version, generated model, and validation report.
- `SolverRun`: explicitly approved backend, solver/version, resource limits, status, logs with secret redaction, and output hash.
- `VerificationReport`: independent feasibility/objective checks, reproducibility metadata, and unresolved limitations.

These records describe the target architecture; no persistent database schema or full target model is implemented. A smaller set of typed, local-only candidate schemas exists in the current prototype.

## Implemented boundary as of 2026-12-15

The current isolated backend package contains typed candidate schemas, one-pass provider-backed extraction, exact source-span checking, deterministic readiness and clarification records, and an offline synthetic CLI. It has no API route, frontend, persistence, academic-database integration, or solver adapter. The one bounded local Qwen smoke completed technically but failed to extract the expected agents and roles; it is not evidence of useful extraction quality. Formal E-CARGO domain mapping still requires review against the source and domain experts. Do not treat generic `AgentRecord` or `RoleRecord` candidates as the formal academic Agent or Role definitions.

## LLM and deterministic responsibilities

| LLM may propose | Deterministic code must decide |
|---|---|
| Candidate entity names and relations from text | Schema validity, ID consistency, unit conversions, and constraint type checking |
| Candidate constraints and clarification questions | Whether a required value is missing or inconsistent |
| Plain-language explanation of a validated result | Feasibility, objective values, solver termination, and post-solve correctness |
| Draft narrative for a report | Whether its claims match verified solver output and approved inputs |

## Evaluation and security

- Evaluate entity/constraint extraction against human-reviewed cases, measuring precision, recall, completeness, and unsupported assumptions.
- Evaluate clarification quality by whether each question resolves a material modeling ambiguity.
- Evaluate formulation correctness separately from solver feasibility and from answer fluency.
- Apply the same provider allowlist, rights checks, minimal context transfer, and disabled-by-default external inference controls as Research Copilot.
- Require explicit user approval before solver execution, billable operations, external data transfer, or publication/export.
- Do not permit arbitrary code execution. Solver adapters must expose typed, audited problem inputs and bounded methods only.

## Reuse of current architecture

The normalized `GenerationRequest`/`GenerationResult` boundary, server-controlled model profiles, capability checks, safe request IDs, and explicit external-inference policy may be reused. Research Copilot's evidence and citation validators are domain-specific and should not be reused as mathematical verification. The MVP boundaries in `AGENTS.md` continue to prohibit implementing Solution Advisor behavior in the current Research Copilot.
