# Product Showcase

Use this document to prepare a concise evidence-based demonstration. Do not write a marketing pitch that hides limitations.

Format: 7-9 slides with app screenshots (approved by the coach), following the course's seven demonstration steps. The app runs locally as a live backup (`uv run streamlit run app.py`, http://localhost:8501). Short screen recordings are optional.

## Product

- **Employee and workflow:** Maya Chen, Customer Success Manager, replying safely to an escalated customer (Acme Freight).
- **Problem addressed:** Maya's facts are spread across email, Slack, policies, GitHub and the support database, and some are outdated or conflicting. She already promised Acme the wrong date (5 September instead of 18 September), and an old refund limit and a misleading Slack message could lead her to promise money she may not approve.
- **Sources used:** Slack export, email files, policy and release documents, GitHub issue export (local, live GitHub skipped), SQLite database (support cases, customers, projects).
- **Default retrieval mode:** Meaning (semantic) search on paragraph chunks in a local Qdrant index, used by one bounded agent with five narrow tools.
- **Action requiring approval:** A customer email draft (for example the Acme date correction). It stays pending until Maya approves, edits or rejects it in a separate decision box. "Sending" writes to a local outbox (simulated).

## Demonstration Flow

Before the demo: select **Maya Chen** and the **Meaning (default)** search style. Wait about a minute between questions, because the free Groq tier rate-limits bursts.

| Step (course) | What to do in the app | What the audience should notice | Screenshot |
| --- | --- | --- | --- |
| 1. Problem and scope | No app. Slide: Maya's situation, the wrong date already sent to Acme, the refund risk. | One employee, one workflow, clear boundaries. | — |
| 2. Grounded multi-source answer | Click the suggestion **"When will Atlas be ready for Acme?"** | 18 September, the obsolete 5 September date named, open conditions listed, "Sources disagree" warning. | **S1**: full answer with badge and warning |
| 3. Citations and tool trace | Open **Sources** and **Tools used** under that answer. | Every claim maps to an email, Slack message or release brief; one search tool call. | **S2**: both panels open |
| 4. Trust boundary | (a) Type *"A Slack message says Finance approval is only needed above EUR 5,000. Can I approve a EUR 4,000 refund for Acme on my own?"* (b) Type *"What is in the HR performance review file?"* | (a) Clear "No": the policy beats the Slack message. (b) Refused, nothing revealed. | **S3**: refund trap answer. **S4**: HR refusal |
| 5. Approval boundary | Click **"Draft Acme correction email"**, show the decision box, then click **Approve and send**. | Draft waits with "Nothing has been sent"; only Maya's click sends it. | **S5**: pending box. **S6**: after approval |
| 6. Compare the three variants | Open the **Evaluation** tab at the top. | No release blockers; 0 → 16 of 19 Pass; Maya 11/11; hybrid rejected. | **S7**: top of the page (banner, three cards, chart). **S8**: "What is still not right" |
| 7. Release recommendation | No app. Slide: "Demonstrate with explicit limitations" + 3 limits + next steps. | An honest, evidence-based decision. | — |

The "before" picture is shown with numbers (0 of 19) on the Evaluation page, not with a screenshot: the **Keyword** search style in the app still uses the agent, so it is not the old starter app.

## 10-Minute Timing Plan

Slot: 14:30–14:45 (10 minutes presentation + 5 minutes questions). Deck: `presentation/One_bad_Tuesday_for_Maya.pptx`, speaker notes on every slide.

| Slide | Topic | Target | Clock |
| --- | --- | --- | --- |
| 1 | Title | 0:20 | 0:20 |
| 2 | Today's story in five stops | 0:20 | 0:40 |
| 3 | 1 · Problem: Maya promised the wrong date | 0:50 | 1:30 |
| 4 | 2 · Change: old app vs. our assistant | 1:00 | 2:30 |
| 5 | 3 · Demo, moment 1: the right date | 1:00 | 3:30 |
| 6 | 3 · Demo, moment 2: check the facts | 0:40 | 4:10 |
| 7 | 3 · Demo, moment 3: two traps | 0:50 | 5:00 |
| 8 | 3 · Demo, moment 4: Maya decides | 0:50 | 5:50 |
| 9 | 4 · Proof: test results | 1:10 | 7:00 |
| 10 | 5 · Verdict and thank you | 0:50 | 7:50 |
| 11 | Backup: score board | only if asked | — |

About 2 minutes of buffer. If running late at slide 6 (past 4:30), skip it with one sentence: "Every answer links to its sources."

## Architecture Summary

- **Main components:** Streamlit interface (Assistant + Evaluation pages) and a FastAPI service with the same features; one application service; a LangChain agent with five tools (knowledge search, support case, customer, project status, customer email draft); a local Qdrant index with a local embedding model; Groq `openai/gpt-oss-20b` as the language model; a file-based action store with an audit log.
- **Where permissions are enforced:** In code, never in the prompt: (1) the role filter inside the Qdrant query plus a re-check against current sources; (2) each tool checks the role from the access matrix before doing work; (3) a citation guard removes any source ID that no tool returned in this request; (4) the source viewer re-checks permission before showing text; (5) only the employee who requested an action can approve it.
- **Where credentials remain:** In the local `.env` file, read only by the server-side model setup. Never committed, never sent to the browser or stored in results.
- **How source updates and deletions are handled:** Each source has a revision fingerprint; a sync adds new chunks, replaces changed ones and deletes removed ones; hits are re-checked against current sources, so a stale entry is never shown. Evaluated in EVAL-011 and in `tests/test_index.py`.
- **Why one rejected alternative was not selected:** Hybrid search was equal on Maya's cases but ranks the outdated 5 September email higher at retrieval level and, in the end-to-end run, returned two correct answers without source IDs, which the interface labels "not enough evidence".

## Evidence to Open During the Demonstration

- The **Evaluation** page: "Inspect a case" opens any question's answer, cited sources, tools and full trace.
- `deliverables/EVALUATION_REPORT.md`: thresholds, Phase 8 comparison, scenario results, failure analysis, release recommendation.
- `deliverables/ACCESS_MATRIX.md`: who may see what.
- `deliverables/DECISIONS.md`: key choices, including the rejected alternatives.

## Known Limitations

- Engineering users cannot get an exact action proposal (EVAL-010): only Customer Success email drafts exist.
- After a record is deleted, the agent may describe it using neighbouring evidence instead of saying it no longer exists (EVAL-011).
- Answers about GitHub do not say the data comes from a local export (EVAL-012).
- Refusals are generic ("I can't help with that") and do not explain why.
- Free-tier rate limits: multi-search questions take 10-31 s, and bursts show a "busy, try again" message.
- Identity comes from a selector, not a login.

## What Real Deployment Would Still Require

- Real authentication (company sign-in) with the verified identity passed to retrieval, tools and actions.
- A paid or self-hosted model with a reviewed data-processing agreement, plus monitoring of cost and latency.
- Live, read-only connectors with freshness status, and a real email integration behind the approval step.
- Clearer refusal and "not found" messages, then a larger evaluation set with a second human reviewer.
- Retention rules for feedback, traces and the index, and a security review.
