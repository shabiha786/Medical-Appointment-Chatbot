from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.config import settings
from app.guardrails import clean_name, normalize_phone


class DoctorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    specialty: str
    fee: int


class SlotOut(BaseModel):
    id: int
    doctor_id: int
    doctor_name: str
    specialty: str
    start_time: datetime
    display_time: str
    is_booked: bool


class AppointmentCreate(BaseModel):
    patient_name: str = Field(..., examples=["Rahul Sharma"])
    phone: str = Field(..., examples=["9876543210"], description="10 digit Indian mobile number")
    slot_id: int = Field(..., gt=0, examples=[1])

    @field_validator("patient_name")
    @classmethod
    def _name(cls, v: str) -> str:
        return clean_name(v)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        return normalize_phone(v)


class RescheduleRequest(BaseModel):
    phone: str = Field(..., examples=["9876543210"], description="Phone number used for booking (verification)")
    new_slot_id: int = Field(..., gt=0, examples=[5])

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        return normalize_phone(v)


class AppointmentOut(BaseModel):
    """Structured booking confirmation."""
    id: int
    patient_name: str
    phone: str
    status: str
    slot_id: int
    doctor_id: int
    doctor_name: str
    specialty: str
    fee: int
    start_time: datetime
    display_time: str


class ChatRequest(BaseModel):
    session_id: str = Field(
        ..., min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$", examples=["user-123"],
        description="Unique ID for each user conversation. Chat memory is linked to this ID.",
    )
    message: str = Field(
        ..., min_length=1, max_length=settings.max_message_chars,
        examples=["I need a skin doctor"],
    )


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    tools_used: list[str] = []


class ChatHistoryItem(BaseModel):
    role: str
    content: str
    created_at: datetime
