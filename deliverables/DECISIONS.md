# Decision Log

Record meaningful product and architecture decisions, not every small edit.

## Decision Template

### Decision: Short descriptive title

- **Phase:**
- **Context:**
- **Options considered:**
- **Coding-agent contribution:**
- **Evidence reviewed:**
- **Decision and owner:**
- **Consequences or follow-up:**
- **Status:** Accepted, revised, or rejected

---

### Decision: Maya Chen (Customer Success) is the primary workflow

- **Phase:** 1 – Frame the product
- **Context:** The fixtures support four personas. The project requires one primary workflow in the Product Brief.
- **Options considered:** (a) Maya, Customer Success; (b) Leo, Engineering, which has the most eval cases; (c) a "whole company" assistant claiming all four personas.
- **Coding-agent contribution:** Mapped the eval cases to personas. Maya's questions touch most risk cases (date conflict, archived policy, support-case lookup, missing answer).
- **Evidence reviewed:** `cases.json` (Maya: EVAL-001, 003, 004, 007); coach guidance on shared and persona prompts.
- **Decision and owner:** Maya is the primary workflow, "reply safely to an escalated customer". Other personas stay selectable for safety tests only. Owner: product owner.
- **Consequences or follow-up:** **Rejected (c)**, because claiming four personas would require extra Priya and Finance eval cases that are not in scope. Every request still runs under exactly one employee's permissions.
- **Status:** Accepted

### Decision: Least-privilege access matrix with default deny

- **Phase:** 2 – Information boundary
- **Context:** Each source must be Allow or Deny per role. Database tables carry no role tags.
- **Options considered:** (a) give Customer Success full customer data including `annual_value_eur`; (b) Finance only for contract value.
- **Coding-agent contribution:** Extracted the per-record `allowed_roles` from all 15 sources and found that Maya cannot see GH-142, the Atlas blocker.
- **Evidence reviewed:** Connector output on 2026-12-01; `database.py` schema.
- **Decision and owner:** Option (b). Maya does not need contract value for her priority questions. Live GitHub issues default to Engineering only. Owner: product owner.
- **Consequences or follow-up:** The Atlas uncertainty for Maya must come from DOC-ATLAS-403, not GH-142. The narrow database tools must drop `annual_value_eur` for non-Finance roles.
- **Status:** Accepted

### Decision: Skip the optional live GitHub connector; Docker only if time allows

- **Phase:** Planning (Phases 4 and 9)
- **Context:** The coach marked Phase 4 (live GitHub) and Phase 9 (Docker) as optional. The project is a 3-day individual delivery.
- **Options considered:** (a) build the live connector with a public repo; (b) use the local GitHub export only.
- **Coding-agent contribution:** Noted that Maya's role can see only one GitHub issue (GH-131), so a live connector adds little value to the chosen workflow.
- **Evidence reviewed:** Access matrix; coach's Discord message on Phases 4–10.
- **Decision and owner:** **Rejected (a)**, chose (b). Docker is deferred to the end of Day 3 if time remains. Owner: product owner.
- **Consequences or follow-up:** EVAL-012 will be reported honestly as "local fallback only, live connector not built". Time goes to the mandatory Phases 5, 6, 7, 8 and 10.
- **Status:** Accepted

### Decision: Default retrieval is semantic search on paragraph chunks

- **Phase:** 5 – Retrieval
- **Context:** The course requires lexical, semantic and hybrid retrieval and a default chosen from evidence, plus a comparison of two chunking choices.
- **Options considered:** (a) lexical baseline; (b) semantic with whole-document chunks; (c) semantic with paragraph chunks; (d) hybrid RRF with either chunking.
- **Coding-agent contribution:** Built a local Qdrant index (all-MiniLM-L6-v2) with stable revision-based chunk IDs, role filtering inside the query plus a re-check against current sources, sync/delete/rebuild, a 0.35 "no good match" bar, RRF hybrid, and a comparison runner over 16 questions.
- **Evidence reviewed:** Retrieval comparison table in EVALUATION_REPORT.md (2026-12-01). Option (c): 0 leaks, 6/6 Maya sources, 3/4 correct abstentions, 3/3 current-over-outdated. Hybrid: 1/3 current-over-outdated.
- **Decision and owner:** Option (c) is the default. **Rejected hybrid (d)**: its lexical vote put the obsolete 5 September email back on top. Lexical stays as the baseline. Owner: product owner.
- **Consequences or follow-up:** The agent (Phase 6) must handle EVAL-007 (related but non-answering evidence) and EVAL-009 (follow-up). Re-check the 0.35 bar with new Phase 8 questions, since it was tuned on the same set.
- **Status:** Accepted
