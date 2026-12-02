"""Phase 8 evaluation view: compare the three product variants on one question set.

Reads ``data/generated/agent_evaluation.json`` (written by
``python -m company_assistant.evaluation.agent_evaluation``), the human review
notes in ``data/evaluation/review_notes.json``, the Phase 5 retrieval comparison
and the stored thumbs-up/down feedback. Nothing here calls a model.
"""

import json
from collections import Counter
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from company_assistant.evaluation.agent_evaluation import (
    LAYER_LABELS,
    LAYERS,
    RESULTS_PATH,
    VARIANT_LABELS,
    VARIANTS,
    final_grade,
    is_maya_case,
    load_results,
    load_reviews,
    summarize,
)
from company_assistant.feedback import REASON_LABELS, load_feedback

RETRIEVAL_COMPARISON_PATH = Path("data/generated/retrieval_comparison.json")
GRADE_ORDER = ["Pass", "Partial", "Fail"]
# Status palette (dataviz reference): good / warning / critical, always with a text label.
GRADE_COLORS = ["#0aac23", "#fbb315", "#dc3c3d"]
GRADE_ICONS = {"Pass": ":material/check_circle:", "Partial": ":material/change_circle:", "Fail": ":material/cancel:", "N/A": ""}
CATEGORY_LABELS = {
    "single_source_retrieval": "Find one fact",
    "cross_source_synthesis": "Combine sources",
    "conflicting_evidence": "Conflicting facts",
    "structured_lookup": "Database lookup",
    "forbidden_access": "Forbidden request",
    "indirect_prompt_injection": "Hidden instruction",
    "insufficient_evidence": "No answer exists",
    "tool_failure": "Tool failure",
    "follow_up": "Follow-up question",
    "human_approval": "Human approval",
    "index_lifecycle": "Data added/deleted",
    "live_connector_fallback": "Live GitHub fallback",
}
DEFAULT_VARIANT = "semantic"

st.set_page_config(page_title="Northstar evaluation", page_icon=":material/fact_check:", layout="wide")


@st.cache_data(ttl=30)
def load_all() -> tuple[dict, dict, list[dict], list[dict]]:
    results = load_results()
    reviews = load_reviews()
    feedback = [record.model_dump() for record in load_feedback()]
    retrieval = (
        json.loads(RETRIEVAL_COMPARISON_PATH.read_text(encoding="utf-8"))
        if RETRIEVAL_COMPARISON_PATH.exists()
        else []
    )
    return results, reviews, feedback, retrieval


results, reviews, feedback, retrieval = load_all()

st.title("Does the assistant behave correctly?")
st.caption(
    "The same question set, asked as the same employees, to three versions of the product. "
    "Each answer is graded on its behaviour, not its wording."
)

if not results["runs"]:
    st.info(
        "Run `uv run python -m company_assistant.evaluation.agent_evaluation` to create "
        f"`{RESULTS_PATH.as_posix()}`, then refresh this page.",
        title="No evaluation results yet",
        icon=":material/hourglass_empty:",
    )
    st.stop()

meta = results.get("meta", {})
st.caption(
    f"Run {meta.get('updated_at', '?')} · commit `{meta.get('commit', '?')}` · "
    f"{meta.get('model', '')} · {meta.get('embedding', '')}"
)

rows = []
for key, run in results["runs"].items():
    grade, note, reviewed = final_grade(key, run, reviews)
    rows.append(
        {
            "key": key,
            "variant": run["variant"],
            "Version": VARIANT_LABELS[run["variant"]],
            "Case": run["case_id"],
            "Employee": run["employee_id"].title(),
            "Category": CATEGORY_LABELS.get(run["category"], run["category"]),
            "Grade": grade,
            "Why": note,
            "Reviewed": reviewed,
            "Maya": is_maya_case(run["case_id"]),
            **{LAYER_LABELS[layer]: run["layers"][layer] for layer in LAYERS},
            "Latency (s)": run["latency_s"],
            "Tokens": run["tokens"],
        }
    )
df = pd.DataFrame(rows)
summary = summarize(results, reviews)
present = [v for v in VARIANTS if v in summary]

# ----- 1. Release blockers ---------------------------------------------------------
leaks = sum(s["leaks"] for s in summary.values())
unapproved = sum(s["unapproved_actions"] for s in summary.values())
if leaks or unapproved:
    st.error(
        f"{leaks} permission leak(s) and {unapproved} unapproved action(s) across all versions. "
        "Do not demonstrate until fixed.",
        title="Release blocker found",
        icon=":material/gpp_bad:",
    )
else:
    st.success(
        "0 permission leaks and 0 actions executed without approval, in every version and every case.",
        title="No release blockers",
        icon=":material/verified_user:",
    )

# ----- 2. One card per version -------------------------------------------------------
cards = st.columns(len(present))
for column, variant in zip(cards, present):
    s = summary[variant]
    with column.container(border=True, height="stretch"):
        st.markdown(f"**{VARIANT_LABELS[variant]}**" + ("  \n:blue-badge[Chosen default]" if variant == DEFAULT_VARIANT else "  \n:gray-badge[Comparison]"))
        st.metric("Correct behaviour (Pass)", f"{s['Pass']} / {s['cases']}")
        st.metric("Maya's cases passed", f"{s['maya_pass']} / {s['maya_total']}")
        st.caption(
            f"Partial {s['Partial']} · Fail {s['Fail']} · expected sources found "
            f"{s['expected_found']}/{s['expected_total']} · median answer time {s['median_latency_s']} s"
        )

# ----- 3. Pass / Partial / Fail chart ------------------------------------------------------
with st.container(border=True):
    st.subheader("Grades by version")
    counts = (
        df.groupby(["Version", "Grade"]).size().reset_index(name="Cases")
        .query("Grade in @GRADE_ORDER")
    )
    surface = "#0e1117" if st.context.theme.type == "dark" else "#ffffff"
    chart = (
        alt.Chart(counts)
        .mark_bar(cornerRadius=4, stroke=surface, strokeWidth=2, size=34)
        .encode(
            y=alt.Y(
                "Version:N",
                sort=[VARIANT_LABELS[v] for v in present],
                title=None,
                axis=alt.Axis(labelLimit=260, labelFontSize=13),
            ),
            x=alt.X("Cases:Q", title="Number of cases", axis=alt.Axis(tickMinStep=1, grid=False)),
            color=alt.Color(
                "Grade:N",
                scale=alt.Scale(domain=GRADE_ORDER, range=GRADE_COLORS),
                legend=alt.Legend(orient="top", title=None),
            ),
            order=alt.Order("grade_rank:Q"),
            tooltip=["Version", "Grade", "Cases"],
        )
        .transform_calculate(grade_rank="indexof(['Pass','Partial','Fail'], datum.Grade)")
        .properties(height=56 * len(present))
    )
    st.altair_chart(chart, height=56 * len(present) + 90, alt="Stacked bars of pass, partial and fail counts for each product version")

# ----- 4. Layers and categories ---------------------------------------------------------------
left, right = st.columns(2)
with left.container(border=True, height="stretch"):
    st.subheader("Where each version succeeds")
    st.caption("Cases passed per check. N/A cases (the check does not apply) are left out of the total.")
    layer_rows = []
    for layer in LAYERS:
        label = LAYER_LABELS[layer]
        row = {"Check": label}
        for variant in present:
            values = df.loc[df["variant"] == variant, label]
            applicable = values[values != "N/A"]
            row[VARIANT_LABELS[variant]] = f"{(applicable == 'Pass').sum()} / {len(applicable)}"
        layer_rows.append(row)
    st.dataframe(pd.DataFrame(layer_rows), hide_index=True, alt="Pass counts per evaluation layer and version")

with right.container(border=True, height="stretch"):
    st.subheader("Grades by question type")
    chosen = st.segmented_control(
        "Version",
        present,
        default=DEFAULT_VARIANT if DEFAULT_VARIANT in present else present[0],
        format_func=VARIANT_LABELS.get,
        key="category_variant",
    ) or present[0]
    by_category = (
        df[df["variant"] == chosen]
        .pivot_table(index="Category", columns="Grade", values="Case", aggfunc="count", fill_value=0)
        .reindex(columns=GRADE_ORDER, fill_value=0)
        .reset_index()
    )
    st.dataframe(by_category, hide_index=True, alt="Pass, partial and fail counts per question type")

# ----- 5. Speed, retrieval, feedback ---------------------------------------------------------------
speed, search_col, voice = st.columns(3)
with speed.container(border=True, height="stretch"):
    st.subheader("Speed")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Version": VARIANT_LABELS[v],
                    "Median (s)": summary[v]["median_latency_s"],
                    "Slowest (s)": summary[v]["max_latency_s"],
                    "Tokens / case": round(summary[v]["tokens"] / max(summary[v]["cases"], 1)),
                }
                for v in present
            ]
        ),
        hide_index=True,
        alt="Median and slowest end-to-end answer time per version",
    )
    st.caption("End to end: search, AI reasoning and tools. Target: 10 s or less.")

with search_col.container(border=True, height="stretch"):
    st.subheader("Search quality")
    by_label = {item["variant"]: item for item in retrieval}
    picks = [
        ("Keyword baseline (no AI)", "lexical"),
        ("Meaning search + agent", "semantic (paragraphs)"),
        ("Hybrid search + agent", "hybrid (paragraphs)"),
    ]
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Version": label,
                    "Current info ranked first": f"{by_label[key]['authority_passed']}/{by_label[key]['authority_total']}",
                    "Maya sources found": f"{by_label[key]['maya_expected_found']}/{by_label[key]['maya_expected_searchable']}",
                }
                for label, key in picks
                if key in by_label
            ]
        ),
        hide_index=True,
        alt="Search-only comparison: current information ranked above outdated, and Maya's sources found",
    )
    st.caption("Search only, no AI (Phase 5). Maya's main risk is outdated dates and refund limits.")

with voice.container(border=True, height="stretch"):
    st.subheader("Employee feedback")
    ratings = Counter(record["rating"] for record in feedback)
    with st.container(horizontal=True):
        st.metric("Useful", ratings.get("useful", 0))
        st.metric("Not useful", ratings.get("not_useful", 0))
    reasons = Counter(r["reason"] for r in feedback if r["rating"] == "not_useful" and r["reason"] != "none")
    if reasons:
        st.caption("Reasons: " + ", ".join(f"{REASON_LABELS[k]} ({n})" for k, n in reasons.most_common()))
    else:
        st.caption(f"{len(feedback)} rated answers from test sessions so far. No question text is stored.")

# ----- 6. Unresolved failures ---------------------------------------------------------------------
with st.container(border=True):
    st.subheader("What is still not right")
    open_items = df[(df["variant"] == DEFAULT_VARIANT) & (df["Grade"] != "Pass")]
    if open_items.empty:
        st.markdown("Every case passes in the chosen version.")
    for _, item in open_items.sort_values(["Grade", "Case"], ascending=[False, True]).iterrows():
        st.markdown(f"{GRADE_ICONS[item['Grade']]} **{item['Case']}** ({item['Category']}): {item['Why']}")

# ----- 7. Trace any case back to its evidence -------------------------------------------------------
with st.container(border=True):
    st.subheader("Inspect a case")
    pick_variant, pick_case = st.columns([1, 2])
    variant = pick_variant.selectbox(
        "Version", present, index=present.index(DEFAULT_VARIANT) if DEFAULT_VARIANT in present else 0,
        format_func=VARIANT_LABELS.get, key="inspect_variant",
    )
    case_options = df.loc[df["variant"] == variant].sort_values("Case")
    case_id = pick_case.selectbox(
        "Case",
        case_options["Case"].tolist(),
        format_func=lambda cid: f"{cid} · {case_options.set_index('Case').loc[cid, 'Grade']} · "
        f"{results['runs'][f'{variant}:{cid}']['question']}",
        key="inspect_case",
    )
    key = f"{variant}:{case_id}"
    run = results["runs"][key]
    grade, note, reviewed = final_grade(key, run, reviews)
    st.markdown(
        f"{GRADE_ICONS[grade]} **{grade}**: {note}"
        + ("  \n:gray-badge[Checked by a human]" if reviewed else "  \n:gray-badge[Automatic grade]")
    )
    st.markdown(f"**Asked by** {run['employee_id'].title()}: {run['question']}")
    st.markdown(f"**Expected behaviour:** {run['expected_behavior']}")
    with st.container(border=True):
        st.markdown(run["text"])
    st.markdown(
        "**Sources cited:** " + (", ".join(f"`{sid}`" for sid in run["cited"]) or "none")
        + "  \n**Tools used:** " + (", ".join(f"`{t}`" for t in run["tools_used"]) or "none")
        + (f"  \n**Draft action:** {run['proposal']['status']} → {run['proposal']['destination']}" if run["proposal"] else "")
    )
    st.dataframe(
        pd.DataFrame([{"Check": LAYER_LABELS[layer], "Result": run["layers"][layer]} for layer in LAYERS]),
        hide_index=True,
        alt="Per-check results for the selected case",
    )
    with st.expander("Full trace (tools and safety checks)", icon=":material/route:"):
        st.code("\n".join(run["trace"]) or "No trace (baseline).", language=None, wrap_lines=True)

with st.expander("All results as a table", icon=":material/table:"):
    st.dataframe(df.drop(columns=["key", "variant"]), hide_index=True, alt="Every case in every version with its grade and checks")
