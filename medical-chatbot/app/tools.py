"""LLM ke tools: schemas (Groq ko dikhane ke liye) + unko run karne wala code."""
import logging
from datetime import date

from sqlalchemy.orm import Session

from app import crud
from app.db import SessionLocal
from app.guardrails import mask_phone_text

logger = logging.getLogger(__name__)

SPECIALTIES = [
    "Dermatologist", "Cardiologist", "Orthopedic", "General Physician", "Pediatrician", "ENT Specialist",
]
_SPEC_HELP = (
    "Dermatologist (skin, hair, rash, acne), Cardiologist (heart, BP), Orthopedic (bones, joints, back pain), "
    "General Physician (fever, cold, general), Pediatrician (children), ENT Specialist (ear, nose, throat)."
)

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_doctors",
            "description": "Search clinic doctors by specialty and/or name. Returns doctor ids, specialty and fee.",
            "parameters": {
                "type": "object",
                "properties": {
                    "specialty": {"type": "string", "enum": SPECIALTIES, "description": _SPEC_HELP},
                    "name": {"type": "string", "description": "Part of the doctor's name"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_available_slots",
            "description": "List upcoming FREE appointment slots (max 10, earliest first). Filter by doctor_id or specialty, and optionally a date.",
            "parameters": {
                "type": "object",
                "properties": {
                    "doctor_id": {"type": "integer"},
                    "specialty": {"type": "string", "enum": SPECIALTIES},
                    "date": {"type": "string", "description": "YYYY-MM-DD"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "book_appointment",
            "description": "Book a slot. Call ONLY after the patient confirmed slot, full name and phone number.",
            "parameters": {
                "type": "object",
                "properties": {
                    "slot_id": {"type": "integer"},
                    "patient_name": {"type": "string"},
                    "phone": {"type": "string", "description": "10 digit Indian mobile number"},
                },
                "required": ["slot_id", "patient_name", "phone"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_my_appointments",
            "description": "List a patient's upcoming booked appointments using their phone number.",
            "parameters": {
                "type": "object",
                "properties": {"phone": {"type": "string"}},
                "required": ["phone"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_appointment",
            "description": "Cancel an appointment. Needs appointment_id and the phone number used for booking.",
            "parameters": {
                "type": "object",
                "properties": {"appointment_id": {"type": "integer"}, "phone": {"type": "string"}},
                "required": ["appointment_id", "phone"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "reschedule_appointment",
            "description": "Move an appointment to a new free slot. Needs appointment_id, phone and new_slot_id.",
            "parameters": {
                "type": "object",
                "properties": {
                    "appointment_id": {"type": "integer"},
                    "phone": {"type": "string"},
                    "new_slot_id": {"type": "integer"},
                },
                "required": ["appointment_id", "phone", "new_slot_id"],
            },
        },
    },
]


# ---------- handlers ----------
def _search_doctors(db: Session, a: dict) -> dict:
    docs = crud.list_doctors(db, a.get("specialty"), a.get("name"))
    return {
        "count": len(docs),
        "doctors": [{"id": d.id, "name": d.name, "specialty": d.specialty, "fee_inr": d.fee} for d in docs],
    }


def _get_slots(db: Session, a: dict) -> dict:
    on_date = date.fromisoformat(a["date"]) if a.get("date") else None
    doctor_id = int(a["doctor_id"]) if a.get("doctor_id") else None
    slots = crud.list_slots(db, doctor_id, a.get("specialty"), on_date, only_free=True, limit=10)
    if not slots:
        return {"count": 0, "slots": [], "note": "No free slots found for this filter."}
    return {
        "count": len(slots),
        "slots": [
            {"slot_id": s.id, "doctor": s.doctor.name, "specialty": s.doctor.specialty, "time": crud.slot_to_dict(s)["display_time"]}
            for s in slots
        ],
    }


def _appt_summary(appt) -> dict:
    d = crud.appt_to_dict(appt, mask=True)
    return {
        "appointment_id": d["id"], "patient_name": d["patient_name"], "doctor": d["doctor_name"],
        "specialty": d["specialty"], "fee_inr": d["fee"], "time": d["display_time"], "status": d["status"],
    }


def _book(db: Session, a: dict) -> dict:
    appt = crud.book_appointment(db, a.get("patient_name", ""), a.get("phone", ""), int(a["slot_id"]))
    return {"result": "booked", "appointment": _appt_summary(appt)}


def _my_appts(db: Session, a: dict) -> dict:
    appts = crud.list_appointments(db, a.get("phone", ""))
    return {"count": len(appts), "appointments": [_appt_summary(x) for x in appts]}


def _cancel(db: Session, a: dict) -> dict:
    appt = crud.cancel_appointment(db, int(a["appointment_id"]), a.get("phone", ""))
    return {"result": "cancelled", "appointment": _appt_summary(appt)}


def _reschedule(db: Session, a: dict) -> dict:
    appt = crud.reschedule_appointment(db, int(a["appointment_id"]), a.get("phone", ""), int(a["new_slot_id"]))
    return {"result": "rescheduled", "appointment": _appt_summary(appt)}


HANDLERS = {
    "search_doctors": _search_doctors,
    "get_available_slots": _get_slots,
    "book_appointment": _book,
    "get_my_appointments": _my_appts,
    "cancel_appointment": _cancel,
    "reschedule_appointment": _reschedule,
}


def execute_tool(name: str, args: dict) -> dict:
    """Tool chalao. Kabhi exception bahar nahi jaata, hamesha dict milta hai (error ho to {"error": ...})."""
    logger.info("tool=%s args=%s", name, mask_phone_text(str(args)))
    handler = HANDLERS.get(name)
    if handler is None:
        return {"error": f"Unknown tool '{name}'"}
    with SessionLocal() as db:
        try:
            return handler(db, args)
        except crud.AppError as e:
            db.rollback()
            return {"error": e.message}
        except (KeyError, TypeError, ValueError) as e:
            db.rollback()
            return {"error": f"Invalid or missing arguments ({type(e).__name__}: {e})"}
        except Exception:
            db.rollback()
            logger.exception("Tool %s crashed", name)
            return {"error": "Internal error while running the tool"}
