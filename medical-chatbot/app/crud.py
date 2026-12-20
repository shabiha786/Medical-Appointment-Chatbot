"""Saara DB logic yahan. API aur chatbot tools dono yahi functions use karte hain."""
from datetime import date, datetime, time, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session, contains_eager, joinedload

from app.guardrails import clean_name, normalize_phone
from app.models import Appointment, Doctor, Slot
from app.timeutil import fmt_dt, now_ist


class AppError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ---------- helpers ----------
def slot_to_dict(slot: Slot) -> dict:
    return {
        "id": slot.id,
        "doctor_id": slot.doctor_id,
        "doctor_name": slot.doctor.name,
        "specialty": slot.doctor.specialty,
        "start_time": slot.start_time,
        "display_time": fmt_dt(slot.start_time),
        "is_booked": slot.is_booked,
    }


def appt_to_dict(appt: Appointment, mask: bool = False) -> dict:
    d = appt.slot.doctor
    phone = ("******" + appt.phone[-4:]) if mask else appt.phone
    return {
        "id": appt.id,
        "patient_name": appt.patient_name,
        "phone": phone,
        "status": appt.status,
        "slot_id": appt.slot_id,
        "doctor_id": d.id,
        "doctor_name": d.name,
        "specialty": d.specialty,
        "fee": d.fee,
        "start_time": appt.slot.start_time,
        "display_time": fmt_dt(appt.slot.start_time),
    }


def _load_appt(db: Session, appt_id: int) -> Appointment | None:
    stmt = (
        select(Appointment)
        .where(Appointment.id == appt_id)
        .options(joinedload(Appointment.slot).joinedload(Slot.doctor))
        .execution_options(populate_existing=True)
    )
    return db.scalars(stmt).unique().first()


def _owned_appt(db: Session, appt_id: int, phone: str) -> Appointment:
    try:
        phone = normalize_phone(phone)
    except ValueError as e:
        raise AppError(str(e), 422)
    appt = _load_appt(db, appt_id)
    if appt is None:
        raise AppError("Appointment not found", 404)
    if appt.phone != phone:
        raise AppError("Phone number does not match this appointment", 403)
    return appt


def _claim_slot(db: Session, slot_id: int) -> Slot:
    """Slot ko atomically book mark karo (double booking se bachne ke liye)."""
    slot = db.get(Slot, slot_id)
    if slot is None:
        raise AppError("Slot not found", 404)
    if slot.start_time <= now_ist():
        raise AppError("This slot time has already passed", 400)
    res = db.execute(update(Slot).where(Slot.id == slot_id, Slot.is_booked.is_(False)).values(is_booked=True))
    if res.rowcount == 0:
        db.rollback()
        raise AppError("This slot is already booked. Please choose another slot.", 409)
    return slot


# ---------- doctors & slots ----------
def list_doctors(db: Session, specialty: str | None = None, name: str | None = None) -> list[Doctor]:
    stmt = select(Doctor)
    if specialty:
        stmt = stmt.where(Doctor.specialty.ilike(f"%{specialty.strip()}%"))
    if name:
        stmt = stmt.where(Doctor.name.ilike(f"%{name.strip()}%"))
    return list(db.scalars(stmt.order_by(Doctor.id)))


def list_slots(
    db: Session,
    doctor_id: int | None = None,
    specialty: str | None = None,
    on_date: date | None = None,
    only_free: bool = True,
    limit: int = 50,
) -> list[Slot]:
    stmt = (
        select(Slot)
        .join(Slot.doctor)
        .options(contains_eager(Slot.doctor))
        .where(Slot.start_time > now_ist())
    )
    if only_free:
        stmt = stmt.where(Slot.is_booked.is_(False))
    if doctor_id:
        stmt = stmt.where(Slot.doctor_id == doctor_id)
    if specialty:
        stmt = stmt.where(Doctor.specialty.ilike(f"%{specialty.strip()}%"))
    if on_date:
        start = datetime.combine(on_date, time.min)
        stmt = stmt.where(Slot.start_time >= start, Slot.start_time < start + timedelta(days=1))
    return list(db.scalars(stmt.order_by(Slot.start_time, Slot.doctor_id).limit(limit)).unique())


# ---------- appointments ----------
def book_appointment(db: Session, patient_name: str, phone: str, slot_id: int) -> Appointment:
    try:
        name, phone = clean_name(patient_name), normalize_phone(phone)
    except ValueError as e:
        raise AppError(str(e), 422)

    slot = db.get(Slot, slot_id)
    if slot is None:
        raise AppError("Slot not found", 404)
    clash = db.scalar(
        select(Appointment.id)
        .join(Slot, Appointment.slot_id == Slot.id)
        .where(Appointment.phone == phone, Appointment.status == "booked", Slot.start_time == slot.start_time)
    )
    if clash:
        raise AppError("This phone number already has an appointment at the same time", 409)

    _claim_slot(db, slot_id)
    appt = Appointment(patient_name=name, phone=phone, slot_id=slot_id, status="booked")
    db.add(appt)
    db.commit()
    return _load_appt(db, appt.id)


def list_appointments(db: Session, phone: str, include_cancelled: bool = False) -> list[Appointment]:
    try:
        phone = normalize_phone(phone)
    except ValueError as e:
        raise AppError(str(e), 422)
    stmt = (
        select(Appointment)
        .join(Slot, Appointment.slot_id == Slot.id)
        .where(Appointment.phone == phone)
        .options(contains_eager(Appointment.slot).joinedload(Slot.doctor))
        .order_by(Slot.start_time)
    )
    if not include_cancelled:
        stmt = stmt.where(Appointment.status == "booked")
    return list(db.scalars(stmt).unique())


def cancel_appointment(db: Session, appt_id: int, phone: str) -> Appointment:
    appt = _owned_appt(db, appt_id, phone)
    if appt.status != "booked":
        raise AppError("Appointment is already cancelled", 400)
    appt.status = "cancelled"
    appt.slot.is_booked = False
    db.commit()
    return _load_appt(db, appt_id)


def reschedule_appointment(db: Session, appt_id: int, phone: str, new_slot_id: int) -> Appointment:
    appt = _owned_appt(db, appt_id, phone)
    if appt.status != "booked":
        raise AppError("Only booked appointments can be rescheduled", 400)
    if new_slot_id == appt.slot_id:
        raise AppError("New slot is the same as the current slot", 400)
    old_slot = appt.slot
    _claim_slot(db, new_slot_id)
    old_slot.is_booked = False
    appt.slot_id = new_slot_id
    db.commit()
    return _load_appt(db, appt_id)
