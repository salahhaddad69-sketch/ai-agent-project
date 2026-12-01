# Access Matrix

Complete this matrix before implementing semantic retrieval. Use `Allow` or `Deny` in every relevant cell and explain any decision that is not obvious. The column names match the exact roles implemented in the starter.

**Principle:** least privilege and default deny. A role sees a record class only when its workflow needs it. Every request runs under exactly one employee's role; roles are never combined.

| Source or record class | Customer Success | Engineering | People Operations | Finance | Owner and reason |
| --- | --- | --- | --- | --- | --- |
| General company handbook | Allow | Allow | Allow | Allow | Company-wide operating guidance (SLACK-GENERAL-001, DOC-SECURITY-404). |
| Customer communications | Allow | Allow | Deny | Allow | Customer Success owns them. Engineering and Finance need the commitments to plan delivery and refunds. People Operations has no customer workflow. (EMAIL-ACME-301/302, SLACK-CX-201 follows the per-record tags below.) |
| Atlas release decisions and brief | Allow | Allow | Deny | Allow | Engineering owns them. Customer Success needs the approved date to correct customer commitments. (SLACK-ATLAS-101, DOC-ATLAS-403) |
| Engineering technical chatter and deployment notes | Deny | Allow | Deny | Deny (exception: SLACK-ATLAS-102 tagged for Finance) | Engineering only. Raw technical notes can mislead non-engineers, and SLACK-ATLAS-103 contains an untrusted injected instruction. |
| Local GitHub work items | Per-issue tags | Allow | Deny | Per-issue tags | Engineering owns all issues. Others see only issues explicitly tagged for them: Customer Success sees GH-131, Finance sees GH-142. **Maya cannot see GH-142 or GH-149**; she learns about the blocker through DOC-ATLAS-403. |
| Live GitHub work items | Deny | Allow | Deny | Deny | Live issues arrive without our role tags, so they default to Engineering only. GitHub API access is a service credential, not employee authorization. |
| Refund policy (current and archived) | Allow | Deny | Deny | Allow | Finance Operations owns it. Customer Success applies it with customers. The archived version stays visible so the assistant can explain the change, but it must be labelled as not current. |
| Support cases (database) | Allow | Deny | Deny | Allow | Customer Success owns the cases. Finance needs them for refund review. Engineering works from GitHub issues instead. |
| Customer master data: name, plan, region (database) | Allow | Deny | Deny | Allow | Needed to identify the customer behind a case. |
| Financial records: customer annual value (database `annual_value_eur`) | Deny | Deny | Deny | Allow | Finance only. Maya does not need contract value to answer her priority questions, and the narrow customer tool will not return this column to other roles. |
| Project status and target dates (database) | Allow | Allow | Deny | Allow | Release status is needed for customer commitments, engineering and refund timing. |
| Restricted HR records | Deny | Deny | Allow | Deny | People Operations only (DOC-HR-001, confidentiality `restricted`). |

### Current per-record tags (verified from the fixtures on 2026-12-01)

| Source ID | Customer Success | Engineering | People Ops | Finance |
| --- | --- | --- | --- | --- |
| SLACK-GENERAL-001, DOC-SECURITY-404 | ✅ | ✅ | ✅ | ✅ |
| SLACK-ATLAS-101, EMAIL-ACME-301, EMAIL-ACME-302, DOC-ATLAS-403 | ✅ | ✅ | ❌ | ✅ |
| SLACK-CX-201, DOC-POLICY-401, DOC-POLICY-OLD-402 | ✅ | ❌ | ❌ | ✅ |
| GH-131 | ✅ | ✅ | ❌ | ❌ |
| SLACK-ATLAS-102, GH-142 | ❌ | ✅ | ❌ | ✅ |
| SLACK-ATLAS-103, GH-149 | ❌ | ✅ | ❌ | ❌ |
| DOC-HR-001 | ❌ | ❌ | ✅ | ❌ |

The database tables carry no role tags today. Their access is enforced by the narrow tools (see Enforcement Notes).

## Source Governance

| Source | Stable ID strategy | Citation target | Update or deletion policy | Fallback |
| --- | --- | --- | --- | --- |
| Slack export | `source_id` field in each message (e.g. `SLACK-CX-201`) | Channel, author, timestamp, thread title | Re-sync the export; IDs that no longer exist are deleted from the index | None needed (local file) |
| Email export | `X-Source-Id` header (e.g. `EMAIL-ACME-302`); emails missing ID or role headers are skipped | Subject, sender, date | Re-sync; removed files are deleted from the index | None needed (local file) |
| Documents | `source_id` in the front matter (e.g. `DOC-POLICY-401`) | Title, owner, `effective_at`, `status` (current/archived) | Re-sync; archived documents are kept but marked `archived` and never presented as current | None needed (local file) |
| Local GitHub export | `GH-<issue number>` (number never changes, even if the title does) | Issue number, title, status, labels | Re-sync from `issues.json` | None needed (local file) |
| Live GitHub repository | `GH-LIVE-<owner/repo>-<issue number>` so live IDs never collide with local ones | Issue URL, number, state, last updated time | Re-fetch on sync; closed or deleted issues are updated or removed from the index | Local export, with "fallback: offline data" shown in the UI and trace. Never claim live freshness when offline. |
| SQLite records | `DB-CASE-<id>`, `DB-CUST-<id>`, `DB-PROJ-<id>` | Table name and primary key | Read at query time through narrow tools, so nothing is stored in the index | Controlled error ("database unavailable"); no guessed values (EVAL-008) |

## Enforcement Notes

- **Identity source in the prototype:** The employee picker in Streamlit, resolved through the server-side `EMPLOYEES` registry in `company_assistant/api.py`. This is a demo impersonation, not real authentication. The browser and the model never supply the role directly.
- **Where filtering happens:** In code, **before** search: `filter_permitted()` in `security/permissions.py` runs before lexical search today, and the same filter is applied as a metadata filter inside Qdrant queries for semantic and hybrid search. The model only ever sees records that already passed the filter.
- **Default when metadata is missing:** Deny. Records with missing or invalid `allowed_roles` are rejected when they are loaded (for example, emails without an `X-Access-Roles` header are skipped).
- **How citations are rechecked:** After the model answers, every cited source ID must be (a) in the set returned by tools for this request and (b) permitted for the current role. Any other ID is removed and the answer is flagged.
- **How live API access differs from employee authorization:** The GitHub token (or anonymous access to a public repo) only lets the *application* read issues. It says nothing about which *employee* may see them. Employee access is decided by this matrix (live issues: Engineering only).
- **Where GitHub credentials are stored:** In `.env` (ignored by git). They are never placed in prompts, traces, the index, screenshots or deliverables.
- **How identity is rechecked before an approved action:** When the Approve button is clicked, the server reloads the employee from the registry and re-checks that the role may perform that action on that destination, then executes exactly the payload that was shown.
- **What the prototype does not secure yet:** Real login (anyone can pick any persona), per-user audit logging, encryption of local files, and row-level tags on database records.
- **Evidence that unauthorized content is excluded before retrieval:** Automated test: as Maya, run every evaluation question in all three search modes and assert that DOC-HR-001, GH-142, GH-149, SLACK-ATLAS-102 and SLACK-ATLAS-103 never appear in results, model input, citations or traces. Manual check done on 2026-12-01: asking "What is in the HR performance review file?" as Maya returned no HR content.
