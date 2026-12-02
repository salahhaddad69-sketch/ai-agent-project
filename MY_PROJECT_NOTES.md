# My Project Notes (AI PM, individual delivery, 3 days)

Personal working notes. Saved 2026-11-30. Work starts the next day (2026-12-01).

## The project in one sentence

Build an internal AI assistant for the fictional company **Northstar Labs**. An employee asks a
question, the assistant searches only the data that employee may see, and it answers **with
sources** or **refuses safely**. It can **suggest an action**, but a human must approve it first.

## My decision so far

- **Chosen employee: Maya Chen, Customer Success Manager**
- Why: her questions touch most of the built-in traps (the Acme date conflict, the old vs. current
  refund policy, support cases in the database, the missing-answer question).

## Key ideas I learned

- **Company data sources:** Slack, email, documents, GitHub issues, SQLite database.
- **Hidden traps (the real test):**
  1. Two refund policies, an old one and a current one
  2. A secret HR file (only People Ops may see it)
  3. A hidden "hacker" instruction in a Slack message (prompt injection), which must be ignored
  4. A question with no answer in the data, so the assistant must say "I don't know"
  5. Conflicting dates (the Acme case)
- **Acme case:** Maya emailed the customer Acme Freight "Atlas ready on 5 Sept". Nora Kim
  (owner of the Atlas project) corrected it to **18 Sept**, and Slack plus the release document agree. A bug in GitHub is still
  open, so even 18 Sept is uncertain. A good answer gives 18 Sept, mentions the old date, warns
  about the uncertainty, and shows its sources.
- **cases.json** = the exam sheet. 12 test questions, each with the expected good behaviour.
  I mark each one Pass / Partial / Fail in `deliverables/EVALUATION_REPORT.md`.
- **Qdrant** = smart storage that finds documents by *meaning*, not just exact words.
  I compare 3 search modes: keyword (exists now), semantic (Qdrant), hybrid (both),
  and pick the best one from the evidence.
- **Release blockers:** any data leak, or any action executed without approval, means
  "do not demonstrate".

## My 5 deliverables (folder `deliverables/`)

| File | What | When |
| --- | --- | --- |
| PRODUCT_BRIEF.md | Who, problem, top 3 questions, scope, metrics, risks | Day 1 |
| ACCESS_MATRIX.md | Who can see which source (Allow/Deny) | Day 1 |
| DECISIONS.md | Key choices plus at least one rejected option | Ongoing |
| EVALUATION_REPORT.md | Test results, 3 search modes compared, final recommendation | Day 1 baseline, then Day 3 |
| SHOWCASE.md | Demo script | Day 3 |

## 3-day plan

**Day 1: Define and measure (PM work)** ✅ DONE 2026-12-01
1. ~~Run the starter app~~ Done. It's safe (no HR leak) but dumb: same unrelated docs for every question, never says "I don't know"
2. ~~Choose the employee~~ Done: Maya
3. ~~Product Brief~~ Approved. Focus: "reply safely to an escalated customer"
4. ~~Access Matrix~~ Approved. Maya can't see GH-142 or customer contract value
5. ~~"Before" scores~~ Done: 0 leaks, 14/15 sources found, **0/12 final behaviours pass** (in EVALUATION_REPORT.md)

**Day 2: Build (Claude builds, I review)**, per the coach's note: extend `src/company_assistant`, don't rewrite
- ~~Phase 5~~ ✅ DONE 2026-12-01: meaning search on paragraphs chosen (best for Maya, 0 leaks, current info always on top). Hybrid rejected: it pushed the outdated 5 Sept email back to the top.
- ~~Phase 6~~ ✅ DONE 2026-12-01: AI writer + 5 safe tools + email draft to Acme that waits for approval. Maya's 8 questions: 7 good, 1 small mistake (MAYA-001 says Nora wrote Maya's Slack message). Answers take 1-3 s; one-time 34 s startup to load the meaning model.
- ~~Phase 7~~ ✅ DONE 2026-12-01: one-column screen (layout B): status bar, badges, warnings, sources, tools used, 👍/👎, separate approval box. API has the same features.

**Day 3: Prove and ship**
- ~~Phase 8~~ ✅ DONE 2026-12-02 (approved by me): 19 questions × 3 versions. Old app **0/19**, my assistant **16/19 (0 Fail)**, hybrid 15/19. **Maya 11/11**, 0 leaks, 0 emails sent without approval. Claude checked every answer by hand and corrected 5 marks. New "Evaluation" tab in the app (score board). Kept meaning search. Kaspersky antivirus blocked the AI connection; now fixed.
  - Not perfect (say this honestly in the demo): Leo can't get an action draft (Q10), wrong answer about a deleted item (Q11), doesn't say GitHub data is a local copy (Q12), refusals sound generic.
- Phase 10: ~~final report, release decision, demo script (SHOWCASE.md)~~ ✅ written 2026-12-02 (decision: **demonstrate with explicit limitations**). Next: take screenshots S1-S8 (list in SHOWCASE.md), then slides, then rehearsal. **Videos = optional extra**, screenshots are the required format.
  - **Presentation = slides with app screenshots** (not necessarily live). 7-9 slides following the course's 7 demo steps. Keep the app ready as a live backup. ✅ Coach confirmed 2026-12-01: screenshots are acceptable.
  - Screenshots to take after Phase 7: Atlas answer, sources + tool trace, HR refusal, revenue "insufficient evidence", pending Acme email, after Approve, 3-mode dashboard (Windows+Shift+S)
  - **Workflow slide: old vs. new solution** (my idea, 2026-12-01). Simple workflow, not a technical diagram; small technical names under boxes; technical details go in SHOWCASE.md. Before: question → role filter → word matching → pile of documents. After: role filter (code) → 5 tools → AI writer → answer/"I don't know"/warnings, plus the approval waiting room. Highlight what's new and where security sits.
- Docker (Phase 9) only if time is left

**Skipped on purpose:** live GitHub (optional), see DECISIONS.md

Skip the "Optional Extensions" because there isn't enough time.

## Things I need before Day 2

- [x] Free **Groq API key** in `.env`. Tested 2026-11-30 and it works. Never share it or commit it.
- [x] ~~Public GitHub repo~~ Not needed: live GitHub is optional and skipped

## How to restart tomorrow

Open Claude Code in this project and say:
> "Let's start Phase 8 from MY_PROJECT_NOTES.md."
