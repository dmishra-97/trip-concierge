import os

import httpx
import streamlit as st

CONCIERGE = os.environ.get("CONCIERGE_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="Trip Concierge Mesh", layout="wide")
st.title("Trip Concierge Mesh")
st.caption("A2A specialists + MCP tools. Search only — never books or pays.")

prompt = st.text_input(
    "Trip request",
    value="4 days in Kyoto, foodie, mid-budget",
)
if st.button("Plan trip") or st.session_state.get("last"):
    with st.spinner("Agents negotiating..."):
        try:
            r = httpx.post(f"{CONCIERGE}/plan", json={"prompt": prompt}, timeout=60.0)
            r.raise_for_status()
            data = r.json()
            st.session_state["last"] = data
        except Exception as exc:
            st.error(str(exc))
            data = st.session_state.get("last")
    if not data:
        st.stop()
    if data.get("refused"):
        st.error(data.get("refusal_reason"))
        st.stop()
    cols = st.columns(3)
    cols[0].metric("Cache", "HIT" if data.get("cache_hit") else "MISS")
    cols[1].metric("LLM", data.get("llm_provider") or "stub")
    itin = data.get("itinerary") or {}
    cols[2].metric("Total USD", f"{itin.get('total_usd', 0):.0f}")
    st.subheader("Agent trace")
    for step in data.get("trace") or []:
        st.write(
            f"**{step['agent']}** — {step['status']} "
            f"({step.get('duration_ms', 0):.0f} ms) "
            f"{'cache' if step.get('cache_hit') else ''} "
            f"{step.get('detail', '')}"
        )
    if data.get("errors"):
        st.warning("Partial plan: " + "; ".join(data["errors"]))
    st.subheader("Itinerary")
    st.json(itin)
    if itin.get("over_budget"):
        st.error("Over budget after negotiation")
    if itin.get("suggested_cuts"):
        st.write("Trade-offs")
        st.json(itin["suggested_cuts"])
