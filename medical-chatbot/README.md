# 🩺 Medical Appointment Chatbot

AI receptionist jo patient se baat karke doctor suggest karta hai (specialty), free slots dikhata hai, aur appointment **book / reschedule / cancel** karta hai. Diagnosis ya dawai kabhi suggest nahi karta.

**Stack:** FastAPI · SQLAlchemy (SQLite) · Groq (Llama 3.3 70B, free tier) with tool calling · Pydantic · Streamlit

> ⚠️ Yeh medical advice nahi hai. Emergency mein 112 par call karein.

## Features
- **Streaming replies** (Server-Sent Events) `POST /chat/stream`
- **Function calling:** 6 tools (search_doctors, get_available_slots, book, my_appointments, cancel, reschedule)
- **Memory:** har `session_id` ki history DB mein (tool calls ke saath, to bot slot yaad rakhta hai)
- **Guardrails:** emergency / self-harm detection (LLM bulaye bina turant reply), no-diagnosis system prompt, phone + name validation, double-booking se bachav (atomic DB update), cancel/reschedule ke liye phone verification, logs mein phone masking
- **Structured outputs:** booking confirmation Pydantic model (`AppointmentOut`)
- Normal REST APIs bhi (bina AI ke) + Swagger docs

## Setup (local, uv ke saath)
[uv](https://docs.astral.sh/uv/) install karein (ek baar):
```bash
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
# Mac/Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```
Phir project mein:
```bash
uv sync                          # .venv banata hai + saari dependencies install (uv.lock se)

copy .env.example .env           # Mac/Linux: cp .env.example .env
# .env kholkar GROQ_API_KEY daalein (https://console.groq.com/keys)

uv run uvicorn app.main:app --reload     # terminal 1: API
uv run streamlit run streamlit_app.py    # terminal 2: chat UI
```
venv activate karne ki zaroorat nahi, `uv run` khud `.venv` use karta hai.

Pehli baar start hone par DB tables, 6 dummy doctors aur agle 7 din ke slots apne aap ban jaate hain.
(Fresh data chahiye to: `uv run python seed.py --reset`)

- Swagger docs: http://127.0.0.1:8000/docs

## Demo flow
1. "Mujhe skin ki problem hai, doctor chahiye"
2. "Kal ke slots dikhao"
3. "5 baje wala book karo" -> bot naam + phone poochega -> confirm
4. "Meri appointments dikhao" -> "Isse parso shift kar do" -> "Cancel kar do"
5. "mujhe seene me dard ho raha hai" -> emergency guardrail

## API endpoints
| Tag | Endpoint |
|---|---|
| Chatbot | `POST /chat/stream` (SSE), `POST /chat`, `GET /chat/{session_id}/history`, `DELETE /chat/{session_id}` |
| Doctors | `GET /doctors?specialty=` |
| Slots | `GET /slots?doctor_id=&specialty=&date=` |
| Appointments | `POST /appointments`, `GET /appointments?phone=`, `PATCH /appointments/{id}/reschedule`, `DELETE /appointments/{id}?phone=` |
| System | `GET /health` |

Streaming ko terminal mein live dekhne ke liye:
```bash
curl -N -X POST http://127.0.0.1:8000/chat/stream -H "Content-Type: application/json" \
  -d '{"session_id":"demo1","message":"Mujhe skin doctor chahiye"}'
```
Events: `{"type":"token"}`, `{"type":"tool"}`, `{"type":"error"}`, `{"type":"done"}`. (Swagger UI streaming live nahi dikhata, isliye Streamlit/curl use karein.)

## Project structure
```
app/
  main.py        FastAPI app + endpoints
  agent.py       Groq streaming + tool-calling loop
  tools.py       Tool schemas + executor
  crud.py        DB logic (API aur tools dono use karte hain)
  guardrails.py  Emergency check, validation, log masking
  memory.py      Chat history (DB)
  models.py / schemas.py / db.py / config.py / seed.py / timeutil.py
streamlit_app.py Chat UI
pyproject.toml   dependencies (uv)
tests/           pytest (API, guardrails, agent streaming with fake Groq)
```

## Tests
```bash
uv run pytest -q
```

## Notes / limitations
- Groq free tier ki rate limits hain; app sirf last `HISTORY_LIMIT` messages bhejta hai aur limit hit hone par friendly error deta hai.
- Auth nahi hai (demo project). Production mein login, rate limiting aur PostgreSQL chahiye.
- Model deprecate ho jaye to `.env` mein `GROQ_MODEL` badal dein.
