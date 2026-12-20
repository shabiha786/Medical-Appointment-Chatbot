# Medical Appointment Chatbot

An AI receptionist that talks to patients, suggests a doctor specialty, shows free appointment slots, and handles appointment booking, rescheduling, and cancellation. It does not diagnose conditions or suggest medicines.

**Stack:** FastAPI, SQLAlchemy (SQLite), Groq (Llama 3.3 70B, free tier) with tool calling, Pydantic, and Streamlit

> This is not medical advice. In an emergency, call 112.

## Features

- Streaming replies using Server-Sent Events at `POST /chat/stream`
- Function calling with six tools: search doctors, get available slots, book, view appointments, cancel, and reschedule
- Database-backed memory for each `session_id`, including tool calls, so the bot can retain relevant slot information
- Guardrails for emergencies and self-harm, no-diagnosis system prompt, phone and name validation, atomic updates to prevent double booking, and phone verification for cancellation/rescheduling
- Structured booking confirmations using the Pydantic `AppointmentOut` model
- Standard REST APIs without AI, plus Swagger documentation

## Local setup with uv

Install uv once:

```bash
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# macOS/Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Then run the project:

```bash
uv sync

copy .env.example .env
# macOS/Linux: cp .env.example .env
# Open .env and add your GROQ_API_KEY from https://console.groq.com/keys

uv run uvicorn app.main:app --reload
uv run streamlit run streamlit_app.py
```

You do not need to activate the virtual environment manually; `uv run` uses `.venv` automatically.

On the first start, the app creates database tables, six sample doctors, and slots for the next seven days.
To reset the data, run:

```bash
uv run python seed.py --reset
```

- Swagger documentation: http://127.0.0.1:8000/docs

## Demo flow

1. "I need to see a skin doctor."
2. "Show me tomorrow's slots."
3. "Book the 5 PM slot." - The bot asks for your name and phone number, then confirms.
4. "Show my appointments." - "Move it to the day after tomorrow." - "Cancel it."
5. "I am having chest pain." - Emergency guardrail response.

## API endpoints

| Tag | Endpoint |
|---|---|
| Chatbot | `POST /chat/stream`, `POST /chat`, `GET /chat/{session_id}/history`, `DELETE /chat/{session_id}` |
| Doctors | `GET /doctors?specialty=` |
| Slots | `GET /slots?doctor_id=&specialty=&date=` |
| Appointments | `POST /appointments`, `GET /appointments?phone=`, `PATCH /appointments/{id}/reschedule`, `DELETE /appointments/{id}?phone=` |
| System | `GET /health` |

View streaming output in a terminal:

```bash
curl -N -X POST http://127.0.0.1:8000/chat/stream -H "Content-Type: application/json" \
  -d "{\"session_id\":\"demo1\",\"message\":\"I need a skin doctor\"}"
```

Event types are `{"type":"token"}`, `{"type":"tool"}`, `{"type":"error"}`, and `{"type":"done"}`.

## Project structure

```text
app/
  main.py        FastAPI app and endpoints
  agent.py       Groq streaming and tool-calling loop
  tools.py       Tool schemas and executor
  crud.py        Database logic
  guardrails.py  Emergency detection, validation, and log masking
  memory.py      Chat history storage
  models.py / schemas.py / db.py / config.py / seed.py / timeutil.py
streamlit_app.py Streamlit chat UI
pyproject.toml  Dependencies
tests/          API, guardrail, and fake-Groq streaming tests
```

## Tests

```bash
uv run pytest -q
```

## Notes and limitations

- Groq free-tier limits apply. The app sends only the latest `HISTORY_LIMIT` messages and returns a friendly error when a limit is reached.
- There is no authentication in this demo. Production use should include login, rate limiting, and PostgreSQL.
- If the model is deprecated, change `GROQ_MODEL` in `.env`.
