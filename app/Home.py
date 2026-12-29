"""TransitPulse Streamlit home page.

The Explorer page was added in T12. The Planner page is still to come (T12
Planner part, after T11). This page must not contain routing, fare, or other
core business logic; core logic lives under ``src/transitpulse/``.

Run locally (after dependencies are installed):
    streamlit run app/Home.py
"""

import streamlit as st

st.set_page_config(page_title="TransitPulse", page_icon="🚌", layout="centered")

st.title("TransitPulse")
st.caption("Your Journey. Your Preferences. Your Best Route.")

st.page_link("pages/1_Explorer.py", label="Open the Explorer: stops, routes and nearby stops")

st.info("The journey Planner is not implemented yet.")
st.caption(
    "Scheduled GTFS data, not live information. TransitPulse is an independent "
    "student project, not affiliated with PT Transportasi Jakarta."
)
