# Solution Advisor Domain Contract

**Status:** implementation-oriented contract requiring E-CARGO expert review. The current code uses generic candidate records; it does not claim a formal E-CARGO model or solve one.

## Academic basis

The inspected source is Haibin Zhu, *E-CARGO and Role-Based Collaboration: Modeling and Solving Problems in the Complex World*, DOI [10.1002/9781119693123](https://onlinelibrary.wiley.com/doi/book/10.1002/9781119693123). The publisher identifies first publication as 27 September 2021 and copyright as © 2022 IEEE. The local PDF is 389 physical pages; printed-page mapping has not been established. The page references below are the book's printed pagination and must be checked by a domain reviewer before they become test gold.

| Concept | Source-supported summary (paraphrased) | Prototype boundary |
|---|---|---|
| E-CARGO components | The text distinguishes first-class Object, Class, Role, Environment, Agent, and Group from second-class Human User, Message, and System (Chapter 4, pp. 103–140). | The prototype does not model this complete component system. |
| Class and Object | A class describes an identifier, object-state structure, function definitions, and interface/message patterns; an object is a class instance with identity and state. | No class/object schema exists in the prototype. |
| Role | A role describes interaction expectations such as incoming/outgoing messages, supplies/demands, and current, potential, or previous agents. | `RoleRecord` is only an extracted candidate label. It omits formal role semantics. |
| Environment | An environment can define role requirements, including role and count ranges, and shared objects. | No environment or role-demand model exists. An omitted staffing limit remains unknown. |
| Agent and Group | Agents carry identity/state and role or qualification capabilities; a group captures agent-role membership in an environment. | `AgentRecord` and entity lists are generic candidates, not formal academic Agent/Group records. |
| Qualification | In GRA, qualification is represented as a value for an agent-role pair, commonly written as matrix entry Q[i,j] in [0,1] (Definition 5.2, p. 143). | Qualitative phrases are retained as qualitative candidates; the prototype does not invent a numeric scale. |
| GRA | The book's base GRA formulation maximizes aggregate qualification subject to assignment and role-workability constraints, including binary assignments and at-most-one role per agent (Definition 5.9, p. 148). | This is one formal model variant, not a universal default. No formulation builder or solver is implemented. |
| GMRA | GMRA extends role assignment to permit an agent to hold a limited number of roles (Definition 6.2, around p. 175). | No GMRA decision variables, constraints, or solver path is implemented. |
| Cooperation and conflict | The book discusses cooperation/conflict factors as influences on agent-role qualification/performance in its GRA+ treatment (including Definition 6.13). These are not automatically equivalent to a hard incompatibility rule. | Preserve the user's stated scope and hardness as unknown unless explicitly specified. Do not convert project-level conflict to same-role conflict. |

## Data semantics enforced by the prototype

- Unknown, explicit zero, a confirmed empty collection, and an omitted collection are distinct states.
- Extracted user facts remain pending review. An LLM confidence value is not a calibrated probability or user confirmation.
- Explicit source spans must match the supplied user description exactly. Unanchored suggestions are dropped or left unresolved; they are not promoted to facts.
- Qualitative qualifications are not converted to numeric Q values without an approved scale.
- A candidate category, readiness label, or valid JSON schema does not establish E-CARGO applicability, mathematical consistency, feasibility, or optimality.

## Unresolved domain questions

1. Which E-CARGO constructs are required for each supported problem type, and when should the system conclude E-CARGO is not applicable?
2. Which reviewed mapping rules connect business-language entities and requirements to Object, Class, Agent, Role, Environment, and Group?
3. Which qualification scales and aggregation assumptions are allowed, if any?
4. How should variants such as GRA, GRA+, and GMRA be selected and distinguished?
5. How should cooperation/conflict factors, hard constraints, soft preferences, time, and resource limits be represented without changing their source scope?

Until those questions are reviewed, this contract is a source-informed engineering boundary, not an approved ontology. No copyrighted source passages are reproduced here.
