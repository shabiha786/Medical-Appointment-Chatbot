import asyncio
import os
from types import SimpleNamespace as NS

os.environ["DATABASE_URL"] = "sqlite:///./test_clinic.db"
os.environ["GROQ_API_KEY"] = "test-key"

import pytest
from fastapi.testclient import TestClient

from app import agent, memory
from app.guardrails import check_emergency, mask_phone_text, normalize_phone
from app.main import app


@pytest.fixture(scope="module")
def client():
    if os.path.exists("test_clinic.db"):
        os.remove("test_clinic.db")
    with TestClient(app) as c:
        yield c
    if os.path.exists("test_clinic.db"):
        os.remove("test_clinic.db")


def test_guardrails():
    assert check_emergency("mujhe seene me dard hai") is not None
    assert check_emergency("I have chest pain") is not None
    assert check_emergency("skin doctor chahiye") is None
    assert normalize_phone("+91 98765-43210") == "9876543210"
    with pytest.raises(ValueError):
        normalize_phone("12345")
    assert "9876543210" not in mask_phone_text("call 9876543210")


def test_booking_flow(client):
    assert client.get("/health").json()["status"] == "ok"
    docs = client.get("/doctors", params={"specialty": "derma"}).json()
    assert len(docs) == 1
    slots = client.get("/slots", params={"doctor_id": docs[0]["id"]}).json()
    assert len(slots) > 5
    s1, s2 = slots[0]["id"], slots[1]["id"]

    r = client.post("/appointments", json={"patient_name": "Rahul Sharma", "phone": "9876543210", "slot_id": s1})
    assert r.status_code == 201, r.text
    appt_id = r.json()["id"]

    # double booking
    r2 = client.post("/appointments", json={"patient_name": "Amit Verma", "phone": "9123456780", "slot_id": s1})
    assert r2.status_code == 409
    # bad phone
    assert client.post("/appointments", json={"patient_name": "A B", "phone": "123", "slot_id": s2}).status_code == 422

    assert len(client.get("/appointments", params={"phone": "9876543210"}).json()) == 1
    # wrong phone cannot cancel
    assert client.delete(f"/appointments/{appt_id}", params={"phone": "9123456780"}).status_code == 403

    r = client.patch(f"/appointments/{appt_id}/reschedule", json={"phone": "9876543210", "new_slot_id": s2})
    assert r.status_code == 200 and r.json()["slot_id"] == s2
    free_ids = [s["id"] for s in client.get("/slots", params={"doctor_id": docs[0]["id"]}).json()]
    assert s1 in free_ids and s2 not in free_ids  # purana slot free ho gaya

    r = client.delete(f"/appointments/{appt_id}", params={"phone": "9876543210"})
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert client.get("/appointments", params={"phone": "9876543210"}).json() == []


# ---------- Fake Groq stream: agent loop test ----------
def _chunk(content=None, tool=None):
    return NS(choices=[NS(delta=NS(content=content, tool_calls=tool))])


def _tc(index, id=None, name=None, args=None):
    return NS(index=index, id=id, function=NS(name=name, arguments=args))


class FakeClient:
    def __init__(self):
        self.calls = 0
        self.chat = NS(completions=NS(create=self.create))

    async def create(self, **kw):
        self.calls += 1
        seen_tool_result = any(m["role"] == "tool" for m in kw["messages"])

        async def gen():
            if not seen_tool_result:
                yield _chunk(tool=[_tc(0, "call_1", "get_available_slots", '{"speci')])
                yield _chunk(tool=[_tc(0, None, None, 'alty": "Dermatologist"}')])
            else:
                for t in ["Ye rahe ", "slots ", "Dr. Anjali ke."]:
                    yield _chunk(content=t)

        return gen()


def test_agent_streaming(client, monkeypatch):
    fake = FakeClient()
    monkeypatch.setattr(agent, "get_client", lambda: fake)

    async def run():
        return [e async for e in agent.stream_agent("sess-1", "skin doctor chahiye")]

    events = asyncio.run(run())
    types = [e["type"] for e in events]
    assert types[0] == "tool" and events[0]["name"] == "get_available_slots"
    assert "".join(e["content"] for e in events if e["type"] == "token") == "Ye rahe slots Dr. Anjali ke."
    assert types[-1] == "done" and fake.calls == 2

    # memory mein tool result bhi save hua, history valid format mein load hoti hai
    hist = memory.load_history("sess-1")
    assert [m["role"] for m in hist] == ["user", "assistant", "tool", "assistant"]
    assert hist[1]["tool_calls"][0]["function"]["name"] == "get_available_slots"
    assert "slot_id" in hist[2]["content"]


def test_chat_endpoints_emergency(client):
    r = client.post("/chat", json={"session_id": "e1", "message": "chest pain ho raha hai"})
    assert r.status_code == 200 and "112" in r.json()["reply"]
    with client.stream("POST", "/chat/stream", json={"session_id": "e2", "message": "saans nahi aa rahi"}) as s:
        body = "".join(s.iter_text())
    assert '"type": "token"' in body and '"type": "done"' in body
    assert len(client.get("/chat/e1/history").json()) == 2
