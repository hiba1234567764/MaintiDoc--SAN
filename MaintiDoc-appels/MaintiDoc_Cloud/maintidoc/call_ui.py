"""Streamlit side of the call panel."""
from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components
from .calls import settings

KEY="maintidoc_call"
_panel=components.declare_component("maintidoc_call",path=str(Path(__file__).parent/"call_component"))

@st.fragment
def call_panel(handler):
    """The browser sends one event at a time and waits for the reply with the same id.

    As a fragment, a call event never reruns (or resets) the question form. The event is
    handled before drawing the panel so that the reply leaves in the same run.
    """
    event=st.session_state.get(KEY)
    if isinstance(event,dict) and event.get("id") and event["id"]!=st.session_state.get("call_handled"):
        st.session_state.call_reply=handler.handle(event)
        st.session_state.call_handled=event["id"]
    # Streamlit fades elements while a run is in progress; keep a live call fully visible.
    st.markdown("<style>.st-key-call_box,.st-key-call_box *{opacity:1!important}</style>",unsafe_allow_html=True)
    with st.container(key="call_box"):
        _panel(reply=st.session_state.get("call_reply"),config=settings(),key=KEY,default=None)
