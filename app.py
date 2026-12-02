"""Northstar internal assistant: entry point with two pages in a top menu.

- Assistant: the employee-facing product (Phase 7), unchanged.
- Evaluation: the Phase 8 comparison of the three product variants.

Run with:  uv run streamlit run app.py
"""

import streamlit as st

page = st.navigation(
    [
        st.Page("app_pages/assistant.py", title="Assistant", icon=":material/chat:", default=True),
        st.Page("app_pages/evaluation.py", title="Evaluation", icon=":material/fact_check:"),
    ],
    position="top",
)
page.run()
