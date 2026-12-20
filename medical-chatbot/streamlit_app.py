"""Chat UI: `streamlit run streamlit_app.py` (pehle FastAPI server chalu rakhein)."""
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
    "search_doctors": "doctors dhoondh raha hoon...",
    "get_available_slots": "available slots check kar raha hoon...",
    "book_appointment": "appointment book kar raha hoon...",
    "get_my_appointments": "aapki appointments dekh raha hoon...",
    "cancel_appointment": "appointment cancel kar raha hoon...",
    "reschedule_appointment": "appointment reschedule kar raha hoon...",
}

with st.sidebar:
    st.header("Settings")
    api_url = st.text_input("API URL", "http://127.0.0.1:8000")
    st.caption(f"Session: `{st.session_state.session_id}`")
    if st.button("🗑️ Nayi chat"):
        try:
            requests.delete(f"{api_url}/chat/{st.session_state.session_id}", timeout=5)
        except requests.RequestException:
            pass
        st.session_state.session_id = f"st-{uuid.uuid4().hex[:10]}"
        st.session_state.messages = []
        st.rerun()
    st.markdown("**Try karein:**\n- Mujhe skin doctor chahiye\n- Kal shaam ke slots dikhao\n- Meri appointments dikhao")
    st.warning("Yeh medical advice nahi hai. Emergency mein 112 par call karein.")

st.title("🩺 Clinic Appointment Assistant")
st.caption("Doctor dhoondhein, slots dekhein, appointment book / reschedule / cancel karein.")

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])


def stream_reply(text: str):
    """SSE events padho aur (kind, value) yield karo."""
    with requests.post(
        f"{api_url}/chat/stream",
        json={"session_id": st.session_state.session_id, "message": text},
        stream=True, timeout=90,
    ) as r:
        r.raise_for_status()
        for line in r.iter_lines(decode_unicode=True):
            if line and line.startswith("data: "):
                yield json.loads(line[6:])


if prompt := st.chat_input("Apna message likhein..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        box = st.empty()
        full = ""
        try:
            for ev in stream_reply(prompt):
                if ev["type"] == "tool":
                    box.markdown(f"_🔧 {TOOL_LABELS.get(ev['name'], 'kaam kar raha hoon...')}_")
                elif ev["type"] == "token":
                    full += ev["content"]
                    box.markdown(full + "▌")
                elif ev["type"] == "error":
                    full += f"\n\n⚠️ {ev['message']}"
            box.markdown(full or "...")
        except requests.RequestException as e:
            full = f"⚠️ Server se connect nahi ho paya: {e}"
            box.markdown(full)
    st.session_state.messages.append({"role": "assistant", "content": full})
