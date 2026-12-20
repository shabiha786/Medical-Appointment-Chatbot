import json
import logging
from contextlib import asynccontextmanager
from datetime import date

from fastapi import Depends, FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session

from app import crud, memory
from app.agent import stream_agent
from app.config import settings
from app.db import get_db
from app.guardrails import PhoneMaskFilter, normalize_phone
from app.schemas import (
    AppointmentCreate, AppointmentOut, ChatHistoryItem, ChatRequest, ChatResponse,
    DoctorOut, RescheduleRequest, SlotOut,
)
from app.seed import ensure_seed

logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
for _h in logging.getLogger().handlers:
    _h.addFilter(PhoneMaskFilter())  # privacy: mask phone numbers in logs
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_seed()  # create tables, dummy doctors, and upcoming slots
    if not settings.groq_api_key:
        logger.warning("GROQ_API_KEY missing: chat endpoints will not work, but other APIs will.")
    yield


app = FastAPI(
    title=f"{settings.clinic_name} - Medical Appointment Chatbot",
    description=(
        "AI receptionist that searches for doctors, checks slots, and handles bookings, rescheduling, and cancellations.\n\n"
        "**For chat** use `POST /chat/stream` for live streaming (used by the Streamlit UI) "
        "or `POST /chat` for a complete response.\n\n"
        "⚠️ This is not medical advice. In an emergency, call 112."
    ),
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(crud.AppError)
async def app_error_handler(_: Request, exc: crud.AppError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


# ------------------------- Health -------------------------
@app.get("/health", tags=["System"], summary="Is the server running?")
def health():
    return {"status": "ok", "llm_configured": bool(settings.groq_api_key), "model": settings.groq_model}


# ------------------------- Chatbot -------------------------
def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@app.post("/chat/stream", tags=["Chatbot"], summary="Chat with the bot (streaming, SSE)")
async def chat_stream(req: ChatRequest):
    """Server-Sent Events: each line uses `data: {json}`. Event types: `token`, `tool`, `error`, `done`.
    Swagger UI may display the response as one complete message instead of live streaming. Use the Streamlit UI or curl for live output."""

    async def gen():
        async for event in stream_agent(req.session_id, req.message):
            yield _sse(event)

    return StreamingResponse(
        gen(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


@app.post("/chat", response_model=ChatResponse, tags=["Chatbot"], summary="Chat with the bot (complete response)")
async def chat(req: ChatRequest):
    parts: list[str] = []
    tools_used: list[str] = []
    async for event in stream_agent(req.session_id, req.message):
        if event["type"] == "token":
            parts.append(event["content"])
        elif event["type"] == "tool":
            tools_used.append(event["name"])
        elif event["type"] == "error":
            parts.append(f"[Error] {event['message']}")
    return ChatResponse(session_id=req.session_id, reply="".join(parts), tools_used=tools_used)


@app.get("/chat/{session_id}/history", response_model=list[ChatHistoryItem], tags=["Chatbot"], summary="View chat history")
def chat_history(session_id: str):
    return [ChatHistoryItem(role=m.role, content=m.content or "", created_at=m.created_at) for m in memory.visible_history(session_id)]


@app.delete("/chat/{session_id}", tags=["Chatbot"], summary="Clear chat memory")
def clear_chat(session_id: str):
    memory.clear_history(session_id)
    return {"detail": "History cleared"}


# ------------------------- Doctors -------------------------
@app.get("/doctors", response_model=list[DoctorOut], tags=["Doctors"], summary="List doctors")
def get_doctors(specialty: str | None = Query(None, examples=["Dermatologist"]), db: Session = Depends(get_db)):
    return crud.list_doctors(db, specialty)


# ------------------------- Slots -------------------------
@app.get("/slots", response_model=list[SlotOut], tags=["Slots"], summary="Available slots")
def get_slots(
    doctor_id: int | None = None,
    specialty: str | None = None,
    on_date: date | None = Query(None, alias="date", description="YYYY-MM-DD"),
    only_free: bool = True,
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    return [crud.slot_to_dict(s) for s in crud.list_slots(db, doctor_id, specialty, on_date, only_free, limit)]


# ------------------------- Appointments -------------------------
@app.post("/appointments", response_model=AppointmentOut, status_code=201, tags=["Appointments"], summary="Book an appointment")
def create_appointment(body: AppointmentCreate, db: Session = Depends(get_db)):
    return crud.appt_to_dict(crud.book_appointment(db, body.patient_name, body.phone, body.slot_id))


@app.get("/appointments", response_model=list[AppointmentOut], tags=["Appointments"], summary="Find appointments by phone number")
def get_appointments(phone: str, include_cancelled: bool = False, db: Session = Depends(get_db)):
    return [crud.appt_to_dict(a) for a in crud.list_appointments(db, phone, include_cancelled)]


@app.patch("/appointments/{appointment_id}/reschedule", response_model=AppointmentOut, tags=["Appointments"], summary="Reschedule an appointment")
def reschedule(appointment_id: int, body: RescheduleRequest, db: Session = Depends(get_db)):
    return crud.appt_to_dict(crud.reschedule_appointment(db, appointment_id, body.phone, body.new_slot_id))


@app.delete("/appointments/{appointment_id}", response_model=AppointmentOut, tags=["Appointments"], summary="Cancel an appointment")
def cancel(appointment_id: int, phone: str = Query(..., description="Phone number used for booking"), db: Session = Depends(get_db)):
    return crud.appt_to_dict(crud.cancel_appointment(db, appointment_id, phone))
