"""Chat UI: start the FastAPI server first, then run `streamlit run streamlit_app.py`."""
import json
import uuid

import requests
import streamlit as st

st.set_page_config(page_title="Clinic Appointment Bot", page_icon="🩺")

if "session_id" not in st.session_state:
    st.session_state.session_id = f"st-{uuid.uuid4().hex[:10]}"
if "messages" not in st.session_state:
    st.session_state.messages = []

TOOL_LABELS = {
    "search_doctors": "Finding doctors...",
    "get_available_slots": "Checking available slots...",
    "book_appointment": "Booking the appointment...",
    "get_my_appointments": "Looking up appointments...",
    "cancel_appointment": "Cancelling the appointment...",
    "reschedule_appointment": "Rescheduling the appointment...",
}

with st.sidebar:
    st.header("Settings")
    api_url = st.text_input("API URL", "http://127.0.0.1:8000")
    st.caption(f"Session: `{st.session_state.session_id}`")
    if st.button("🗑️ New chat"):
        try:
            requests.delete(f"{api_url}/chat/{st.session_state.session_id}", timeout=5)
        except requests.RequestException:
            pass
        st.session_state.session_id = f"st-{uuid.uuid4().hex[:10]}"
        st.session_state.messages = []
        st.rerun()
    st.markdown("**Try:**\n- I need a skin doctor\n- Show me tomorrow evening's slots\n- Show my appointments")
    st.warning("This is not medical advice. In an emergency, call 112.")

st.title("🩺 Clinic Appointment Assistant")
st.caption("Find doctors, view slots, and book, reschedule, or cancel appointments.")

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])


def stream_reply(text: str):
    """Read SSE events and yield each event."""
    with requests.post(
        f"{api_url}/chat/stream",
        json={"session_id": st.session_state.session_id, "message": text},
        stream=True, timeout=90,
    ) as r:
        r.raise_for_status()
        for line in r.iter_lines(decode_unicode=True):
            if line and line.startswith("data: "):
                yield json.loads(line[6:])


if prompt := st.chat_input("Type your message..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        box = st.empty()
        full = ""
        try:
            for ev in stream_reply(prompt):
                if ev["type"] == "tool":
                    box.markdown(f"_🔧 {TOOL_LABELS.get(ev['name'], 'Working...')}_")
                elif ev["type"] == "token":
                    full += ev["content"]
                    box.markdown(full + "▌")
                elif ev["type"] == "error":
                    full += f"\n\n⚠️ {ev['message']}"
            box.markdown(full or "...")
        except requests.RequestException as e:
            full = f"⚠️ Could not connect to the server: {e}"
            box.markdown(full)
    st.session_state.messages.append({"role": "assistant", "content": full})
