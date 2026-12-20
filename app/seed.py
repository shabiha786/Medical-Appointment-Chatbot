"""Create dummy doctors and slots for the next N days. Safe to run repeatedly without duplicates."""
import argparse
from datetime import datetime, time, timedelta

from sqlalchemy import select

from app.config import settings
from app.db import Base, SessionLocal, engine
from app.models import Doctor, Slot
from app.timeutil import now_ist

DOCTORS = [
    ("Dr. Anjali Mehta", "Dermatologist", 600),
    ("Dr. Rohan Kapoor", "Cardiologist", 900),
    ("Dr. Sameer Khan", "Orthopedic", 700),
    ("Dr. Priya Sharma", "General Physician", 400),
    ("Dr. Neha Joshi", "Pediatrician", 500),
    ("Dr. Arjun Nair", "ENT Specialist", 650),
]
SLOT_HOURS = [10, 11, 12, 16, 17, 18]  # Clinic hours: 10 AM-1 PM and 4 PM-7 PM


def ensure_seed() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if not db.scalar(select(Doctor.id).limit(1)):
            db.add_all([Doctor(name=n, specialty=s, fee=f) for n, s, f in DOCTORS])
            db.commit()

        doctors = list(db.scalars(select(Doctor)))
        now = now_ist()
        existing = {(d, t) for d, t in db.execute(select(Slot.doctor_id, Slot.start_time))}
        new_slots = []
        for offset in range(settings.slot_days_ahead + 1):
            day = (now + timedelta(days=offset)).date()
            if day.weekday() == 6:  # Sunday off
                continue
            for doc in doctors:
                for h in SLOT_HOURS:
                    start = datetime.combine(day, time(h, 0))
                    if start > now and (doc.id, start) not in existing:
                        new_slots.append(Slot(doctor_id=doc.id, start_time=start, is_booked=False))
        db.add_all(new_slots)
        db.commit()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="Drop all tables and create fresh data")
    args = parser.parse_args()
    if args.reset:
        Base.metadata.drop_all(engine)
    ensure_seed()
    print("Seed done: doctors + upcoming slots ready.")


if __name__ == "__main__":
    main()
