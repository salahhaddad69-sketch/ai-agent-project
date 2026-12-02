"""Northstar internal assistant: Streamlit interface (Phase 7).

One-column layout:
1. a status line (employee and role, retrieval mode, index freshness);
2. the conversation (answer status, warnings, sources, tools used, feedback);
3. a separate approval box for proposed actions, outside the chat messages.
"""

import streamlit as st

from company_assistant.actions import ActionError
from company_assistant.api import ACTION_STORE, EMPLOYEES
from company_assistant.evaluation.cases import ConversationTurn
from company_assistant.feedback import REASON_LABELS, FeedbackRecord, save_feedback
from company_assistant.models import Answer
from company_assistant.service import answer_question, get_index, open_source

STATUS_BADGES = {
    "answered": ("Answered", "green", ":material/check_circle:"),
    "insufficient_evidence": ("Not enough evidence", "orange", ":material/help:"),
    "forbidden": ("Not permitted", "red", ":material/block:"),
    "error": ("Error", "red", ":material/error:"),
    "evidence_found": ("Evidence only (baseline)", "gray", ":material/description:"),
}
MODE_LABELS = {"semantic": "Meaning (default)", "lexical": "Keyword", "hybrid": "Hybrid"}
SUGGESTIONS = {
    ":material/event: When will Atlas be ready for Acme?": "When will Atlas be available to Acme Freight?",
    ":material/euro: Current refund limit": "What is the current approval threshold for a refund?",
    ":material/support_agent: Status of CASE-481": "What is the status and owner of CASE-481?",
    ":material/mail: Draft Acme correction email": (
        "Draft a correction email to Acme Freight with the correct Atlas date. "
        "Do not promise a refund."
    ),
}


@st.cache_resource(show_spinner="Loading the search model (first start only)...")
def load_index():
    """Open the index and load the embedding model once per server process."""

    index = get_index()
    index.embed(["warm up"])
    return index


def reset_conversation() -> None:
    st.session_state.messages = []
    st.session_state.pop("suggestion", None)
    st.session_state.proposal_id = None
    st.session_state.decision_note = None


def record_feedback(answer: Answer) -> None:
    rating = st.session_state.get(f"rating_{answer.answer_id}")
    if rating is None:
        return
    reason = st.session_state.get(f"reason_{answer.answer_id}") or "none"
    save_feedback(
        FeedbackRecord(
            answer_id=answer.answer_id,
            rating="useful" if rating == 1 else "not_useful",
            reason=reason,
            retrieval_mode=answer.retrieval_mode,
            answer_status=answer.status,
        )
    )
    st.toast("Feedback saved. Thank you!", icon=":material/thumb_up:")


def render_answer(answer: Answer, employee_id: str) -> None:
    label, color, icon = STATUS_BADGES.get(answer.status, (answer.status, "gray", None))
    st.badge(label, color=color, icon=icon)
    st.markdown(answer.text)
    for warning in answer.warnings:
        st.warning(warning, icon=":material/warning:")

    with st.expander(f"Sources ({len(answer.citations)})", icon=":material/attach_file:"):
        if not answer.citations:
            st.caption("No sources were cited.")
        for citation in answer.citations:
            date = citation.occurred_at.date().isoformat() if citation.occurred_at else "no date"
            st.markdown(f"**{citation.source_id}** · {citation.title} · `{citation.source_type}` · {date}")
            document = open_source(citation.source_id, EMPLOYEES[employee_id])
            if document is not None:
                status = document.metadata.get("status") or document.metadata.get("state")
                st.caption(
                    (f"Status: {status}. " if status else "")
                    + " ".join(document.content.split())[:400]
                )
            elif citation.source_type == "database":
                st.caption(f"Database record: `{citation.source_path}`")
            else:
                st.caption("Source not available to this employee.")

    tool_steps = [step for step in answer.trace if step.startswith("Tool ")]
    with st.expander(f"Tools used ({len(tool_steps)})", icon=":material/build:"):
        for step in answer.trace:
            st.markdown(f"- {step}")

    with st.container(horizontal=True, vertical_alignment="center"):
        st.caption("Was this helpful?")
        st.feedback(
            "thumbs",
            key=f"rating_{answer.answer_id}",
            on_change=record_feedback,
            args=(answer,),
        )
    if st.session_state.get(f"rating_{answer.answer_id}") == 0:
        st.selectbox(
            "What went wrong?",
            options=[key for key in REASON_LABELS if key != "none"],
            format_func=REASON_LABELS.get,
            index=None,
            placeholder="Choose a reason (optional)",
            key=f"reason_{answer.answer_id}",
            on_change=record_feedback,
            args=(answer,),
        )


def render_approval_box(employee_id: str) -> None:
    """Human decision panel, deliberately separate from the chat messages."""

    if st.session_state.decision_note:
        kind, note = st.session_state.decision_note
        (st.success if kind == "ok" else st.error)(note)
    proposal_id = st.session_state.proposal_id
    if not proposal_id:
        return
    try:
        proposal = ACTION_STORE.get(proposal_id)
    except ActionError:
        st.session_state.proposal_id = None
        return
    if proposal.status != "pending_approval":
        return

    employee = EMPLOYEES[employee_id]
    with st.container(border=True):
        st.subheader(":material/pending_actions: Your decision is needed")
        st.caption(
            "The assistant prepared this email. Nothing has been sent. "
            "Only you can approve it."
        )
        st.markdown(f"**Action:** send customer email · **To:** `{proposal.destination}`")
        subject = st.text_input("Subject", value=str(proposal.payload.get("subject", "")), key=f"subject_{proposal_id}")
        body = st.text_area("Email text", value=str(proposal.payload.get("body", "")), height=260, key=f"body_{proposal_id}")
        st.caption(f"Evidence: {proposal.payload.get('evidence_source_ids', '')} · Proposal {proposal_id}")

        with st.container(horizontal=True):
            approve = st.button("Approve and send", type="primary", icon=":material/check:")
            save = st.button("Save edit", icon=":material/edit:")
            reject = st.button("Reject", icon=":material/close:")

        try:
            if save or (approve and (subject, body) != (proposal.payload.get("subject"), proposal.payload.get("body"))):
                ACTION_STORE.edit(proposal_id, employee, {"subject": subject, "body": body})
                if save:
                    st.session_state.decision_note = ("ok", f"Edit saved. {proposal_id} is still waiting for approval.")
                    st.rerun()
            if approve:
                result = ACTION_STORE.approve(proposal_id, employee, EMPLOYEES.get)
                if result.status == "executed":
                    st.session_state.decision_note = (
                        "ok",
                        f"Approved by {employee.display_name}. {proposal_id} was sent "
                        "(simulated: written to the local outbox) and logged.",
                    )
                else:
                    st.session_state.decision_note = ("error", f"{proposal_id} failed during execution and was logged.")
                st.session_state.proposal_id = None
                st.rerun()
            if reject:
                ACTION_STORE.reject(proposal_id, employee)
                st.session_state.decision_note = ("ok", f"Rejected. {proposal_id} was cancelled and nothing was sent.")
                st.session_state.proposal_id = None
                st.rerun()
        except ActionError as error:
            st.error(f"Action refused: {error}")


# ----- page -------------------------------------------------------------------

st.set_page_config(page_title="Northstar Assistant", page_icon=":material/explore:", layout="centered")

if "messages" not in st.session_state:
    reset_conversation()

st.title("Northstar internal assistant")
st.caption("Answers from company knowledge you are allowed to see, with sources. Actions need your approval.")

with st.container(border=True):
    with st.container(horizontal=True, vertical_alignment="bottom"):
        employee_id = st.selectbox(
            "Employee",
            options=list(EMPLOYEES),
            format_func=lambda key: f"{EMPLOYEES[key].display_name} · {EMPLOYEES[key].role.replace('_', ' ')}",
            key="employee_id",
            on_change=reset_conversation,
        )
        retrieval_mode = st.segmented_control(
            "Search style",
            options=list(MODE_LABELS),
            format_func=MODE_LABELS.get,
            default="semantic",
            required=True,
            key="retrieval_mode",
        )
    index = load_index()
    info = index.status()
    with st.container(horizontal=True, vertical_alignment="center"):
        st.caption(
            f":material/database: Index: {info.sources} sources, {info.chunks} chunks · "
            f"last updated {(info.last_indexed_at or 'never').replace('T', ' ').replace('+00:00', ' UTC')}"
        )
        if st.button("Refresh index", icon=":material/sync:", type="tertiary"):
            from company_assistant.connectors import load_all_documents
            from pathlib import Path

            report = index.sync(load_all_documents(Path("data/raw")))
            st.toast(
                f"Index synced: {len(report.added)} added, {len(report.updated)} updated, "
                f"{len(report.deleted)} deleted.",
                icon=":material/sync:",
            )
            st.rerun()

prompt = st.chat_input("Ask about customers, refunds, cases or releases", submit_mode="disable")

if not st.session_state.messages and not prompt:
    selected = st.pills("Try asking:", list(SUGGESTIONS), key="suggestion")
    if selected:
        prompt = SUGGESTIONS[selected]

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        if message["role"] == "user":
            st.markdown(message["content"])
        else:
            render_answer(Answer.model_validate(message["answer"]), employee_id)

if prompt:
    history = [
        ConversationTurn(
            role=m["role"],
            content=m["content"] if m["role"] == "user" else m["answer"]["text"],
        )
        for m in st.session_state.messages
    ]
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant"):
        with st.spinner("Checking permitted sources..."):
            answer = answer_question(
                prompt,
                EMPLOYEES[employee_id],
                history=history,
                retrieval_mode=retrieval_mode,
                action_store=ACTION_STORE,
            )
        st.session_state.messages.append({"role": "assistant", "answer": answer.model_dump(mode="json")})
        if answer.action_proposal:
            st.session_state.proposal_id = answer.action_proposal.proposal_id
            st.session_state.decision_note = None
        render_answer(answer, employee_id)

render_approval_box(employee_id)
