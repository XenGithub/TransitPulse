"""TransitPulse Streamlit home page (placeholder).

Created in T03 as a skeleton only. The real Explorer and Planner pages are
implemented in T12. This placeholder must not contain routing, fare, or other
core business logic; core logic lives under ``src/transitpulse/``.

Run locally (after dependencies are installed):
    streamlit run app/Home.py
"""

import streamlit as st

st.set_page_config(page_title="TransitPulse", page_icon="🚌")

st.title("TransitPulse")
st.caption("Your Journey. Your Preferences. Your Best Route.")

st.info(
    "Project status: documentation and skeleton phase. "
    "The planner and explorer are not implemented yet."
)
