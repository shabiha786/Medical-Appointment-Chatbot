"""Safety + input validation + privacy (log masking)."""
import logging
import re

from app.config import settings

# ---------- Emergency detection (English) ----------
_MEDICAL_EMERGENCY = [
    r"chest\s*pain", r"heart\s*attack", r"can'?t\s*breathe", r"cannot\s*breathe",
    r"difficulty\s*(in\s*)?breathing", r"shortness\s*of\s*breath", r"unconscious",
    r"seizure", r"\bstroke\b", r"severe\s*bleeding", r"overdose", r"poison",
]
_SELF_HARM = [
    r"suicide", r"kill\s*myself", r"end\s*my\s*life",
    r"want\s*to\s*die",
]
_MEDICAL_RE = re.compile("|".join(_MEDICAL_EMERGENCY), re.IGNORECASE)
_SELF_HARM_RE = re.compile("|".join(_SELF_HARM), re.IGNORECASE)


def check_emergency(text: str) -> str | None:
    """Return a ready-made emergency response without calling the LLM, otherwise return None."""
    num = settings.emergency_number
    if _SELF_HARM_RE.search(text):
        return (
            "I am very concerned about you. You are not alone. Please speak with someone you trust now "
            f"or call the emergency number {num}. In India, the free 24/7 mental health helpline "
            "Tele-MANAS is available at 14416. I am an appointment assistant, but it is important "
            "that you reach the right people for support."
        )
    if _MEDICAL_RE.search(text):
        return (
            "⚠️ This could be an emergency. If this is happening now or is severe, "
            f"**call {num} immediately** or go to the nearest hospital emergency department. "
            "I cannot provide medical advice.\n\n"
            "If this is not an emergency and you want to book a normal appointment, "
            "tell me which doctor you need and I will help."
        )
    return None


# ---------- Input validation ----------
def normalize_phone(raw: str) -> str:
    """Normalize an Indian mobile number to 10 digits, raising ValueError if invalid."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise ValueError("Invalid phone number. Enter a 10-digit Indian mobile number starting with 6-9.")
    return digits


def clean_name(raw: str) -> str:
    name = re.sub(r"\s+", " ", (raw or "").strip())
    if not (2 <= len(name) <= 60) or not re.fullmatch(r"[^\W\d_]+(?:[ .'\-][^\W\d_]+)*\.?", name):
        raise ValueError("Invalid patient name. Use letters only, with 2 to 60 characters.")
    return name


# ---------- Privacy: mask phones in logs ----------
_PHONE_IN_TEXT = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?([6-9]\d{9})(?!\d)")


def mask_phone_text(text: str) -> str:
    return _PHONE_IN_TEXT.sub(lambda m: "XXXXXX" + m.group(1)[-4:], text)


class PhoneMaskFilter(logging.Filter):
    """Logging filter that prevents full phone numbers from appearing in logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = mask_phone_text(record.getMessage())
        record.args = ()
        return True
