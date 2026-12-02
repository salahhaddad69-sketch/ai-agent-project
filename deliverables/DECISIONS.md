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

### Decision: One bounded agent with five narrow tools; the action is a customer email draft

- **Phase:** 6 – Tools and agent
- **Context:** The course requires 4–5 typed tools, one bounded agent and one action that cannot execute without separate human approval.
- **Options considered:** Action (A) draft a correction email to the customer; (B) escalate the CASE-481 refund to Finance. Tool sets with or without a free-form database query.
- **Coding-agent contribution:** Built `search_company_knowledge`, `get_support_case`, `get_customer` (hides `annual_value_eur` from non-Finance roles), `get_project_status` and `propose_customer_email`. All are read-only with validated input and role checks, and each was tested directly with normal, denied, empty and failure inputs (tests/test_tools.py). Added an approval store with propose, edit, reject, approve, identity re-check, simulated execution to a local outbox, and an audit log.
- **Evidence reviewed:** 48 offline tests pass. A real Groq run on 2026-12-01 drafted the Acme correction (to `operations@acmefreight.example`, 18 September, no refund promise); it stayed pending, the outbox stayed empty until approval, and the audit showed proposed → approved → executed.
- **Decision and owner:** Action (A), because it is the product's core story ("reply safely to an escalated customer"). **Rejected (B)** as less central to the workflow. **Rejected** any free-form SQL tool. Owner: product owner.
- **Consequences or follow-up:** The recipient must be a customer address found in sources the employee may read, and the evidence IDs must come from this request's tool results. Phase 7 adds the separate Approve / Edit / Reject controls.
- **Status:** Accepted

### Decision: Coach's shared prompt + persona prompt, with code guards

- **Phase:** 6 – Agent behavior
- **Context:** The coach provided a shared system prompt and per-persona workflow prompts and stressed that prompts are not security.
- **Options considered:** (a) a prompt-only approach; (b) the coach's prompts plus code-level guards.
- **Coding-agent contribution:** Used the coach's prompts verbatim, plus a short "answer format" section (cite `[SOURCE-ID]`, start with "Insufficient evidence:" when evidence does not answer). Added one sentence to Maya's persona: present delivery dates as targets, name open conditions, and cite the outdated commitment. Code guards: citations must be IDs returned by tools in this request (others are removed and flagged); no verifiable citation means never "answered"; tool calls capped at 5 and model calls at 7; clear "busy" message on Groq rate limits.
- **Evidence reviewed:** Without the persona sentence, EVAL-003 stated 18 September as certain; with it, the answer lists the four open release conditions. Expected answers are kept out of the prompt (tests/test_agent.py).
- **Decision and owner:** Option (b). **Rejected (a)** because the prompt alone cannot stop invented citations or leaks. Owner: product owner.
- **Consequences or follow-up:** Observed grounding error: in MAYA-001 the model attributed Maya's own Slack message (SLACK-CX-201) to Nora Kim. Re-check in Phase 8; consider showing authors more prominently.
- **Status:** Accepted

### Decision: One-column interface with a separate approval box

- **Phase:** 7 – Product experience
- **Context:** The interface must show identity and role, answer status, retrieval mode, citations, warnings, the tool trace, index status and feedback, and keep action approval separate from the chat. The final presentation uses screenshots.
- **Options considered:** (A) a sidebar with status and the approval panel; (B) one column with a status bar on top, the chat, and a framed approval box below the chat.
- **Coding-agent contribution:** Built option B in Streamlit: status bar (employee, search style, index freshness + refresh), status badges, plain-language warnings (insufficient evidence, outdated or conflicting information corrected, archived source, removed citation, embedded instructions ignored, action pending), a sources panel that re-checks permission before showing original text, a tools-used panel, thumbs feedback with an optional reason, and the approval box (approve / save edit / reject). The embedding model is preloaded once. FastAPI got matching endpoints (`/ask`, `/ask/baseline`, `/status`, `/actions/{id}` approve/edit/reject, `/feedback`). The answer contract gained `answer_id` and `warnings`.
- **Evidence reviewed:** Headless Streamlit run: draft request → "Answered" + pending warning + decision box → Approve → confirmation, box removed, no exceptions. 56 offline tests pass, including the API identity, approval and feedback tests.
- **Decision and owner:** Option B: easier to read and wider for screenshots. **Rejected (A)**, the sidebar layout. Owner: product owner.
- **Consequences or follow-up:** Feedback stores only answer ID, rating, reason, retrieval mode, status and time (`data/feedback/`, not committed). The "Sources disagree" warning uses a keyword heuristic, so it may miss or over-flag conflicts; review it in Phase 8.
- **Status:** Accepted

### Decision: Keep semantic search + agent after the end-to-end comparison

- **Phase:** 8 – Evaluation
- **Context:** The course requires comparing the lexical baseline, semantic + agent and hybrid + agent on the same question set, with thresholds fixed before the results, and confirming the default from evidence.
- **Options considered:** (a) keyword baseline (no model); (b) semantic + agent (current default); (c) hybrid + agent.
- **Coding-agent contribution:** Built a resumable evaluation runner (19 cases: 12 supplied + 7 Maya cases, three of them new: injection as Maya, email approval, EUR 5,000 Slack trap), layer-by-layer scoring rules with offline tests, setups for the database failure and the index add/delete case, pacing for the free Groq tier, and an Evaluation page in the app. Read every answer and corrected 5 automatic grades (`data/evaluation/review_notes.json`).
- **Evidence reviewed:** EVALUATION_REPORT.md, Phase 8 section (2026-12-02). Baseline 0 Pass; semantic 16 Pass / 3 Partial / 0 Fail; hybrid 15 / 4 / 0. Both agent variants: Maya 11/11, 0 leaks, 0 unapproved actions. Semantic 18/18 correct answer-or-refuse, hybrid 16/18 (two correct answers without source IDs labelled "not enough evidence").
- **Decision and owner:** Keep (b). **Rejected (c)** again: equal on Maya's cases, but it produced uncited answers and ranks outdated evidence higher at retrieval level. Owner: product owner (confirmed 2026-12-02).
- **Consequences or follow-up:** Known limits to state in the demo: no engineering action proposals (EVAL-010), the agent answers about a deleted record from other evidence (EVAL-011), no local-export disclosure for GitHub (EVAL-012), generic refusal wording, and slow abstention on unanswerable questions under the free-tier rate limit.
- **Status:** Accepted

### Decision: Release recommendation – demonstrate with explicit limitations

- **Phase:** 10 – Decide and demonstrate
- **Context:** The final decision must follow the evidence: any permission leak or unapproved action blocks the demonstration regardless of averages; other measures are judged against the thresholds set on Day 1.
- **Options considered:** (a) demonstrate; (b) demonstrate with explicit limitations; (c) do not demonstrate yet.
- **Coding-agent contribution:** Checked every Day 1 threshold against the Phase 8 results, listed residual risks, and drafted the demonstration script in SHOWCASE.md.
- **Evidence reviewed:** EVALUATION_REPORT.md (Phase 8 comparison, scenario results, failure analysis). 0 leaks and 0 unapproved actions in 57 runs; semantic + agent 16/19 Pass, 0 Fail, Maya 11/11; baseline 0/19.
- **Decision and owner:** (b). **Rejected (a)** because known limitations (EVAL-010, 011, 012, generic refusals, free-tier latency, no real authentication) must be stated in the demo, not hidden. **Rejected (c)** because neither release blocker occurred. Owner: product owner.
- **Consequences or follow-up:** The demo shows one limitation openly (the evaluation page's "What is still not right" list). Next improvements, in order: say "not found" for deleted or missing records, explain refusals (restricted vs. no source), disclose the local GitHub export, real authentication before any real use.
- **Status:** Accepted
