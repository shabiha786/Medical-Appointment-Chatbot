"""Safety + input validation + privacy (log masking)."""
import logging
import re

from app.config import settings

# ---------- Emergency detection (English + Hinglish) ----------
_MEDICAL_EMERGENCY = [
    r"chest\s*pain", r"heart\s*attack", r"can'?t\s*breathe", r"cannot\s*breathe",
    r"difficulty\s*(in\s*)?breathing", r"shortness\s*of\s*breath", r"unconscious",
    r"seizure", r"\bstroke\b", r"severe\s*bleeding", r"overdose", r"poison",
    r"seene\s*(mein|me)\s*(tez\s*)?dard", r"chest\s*(mein|me)\s*dard", r"saans\s*(nahi|nhi)",
    r"saans\s*lene\s*(mein|me)", r"behosh", r"dil\s*ka\s*daura", r"heart\s*attack",
    r"khoon\s*(bahut|bohot|ruk\s*nahi)", r"zeher", r"dora\s*pad",
]
_SELF_HARM = [
    r"suicide", r"kill\s*myself", r"end\s*my\s*life", r"khudkushi", r"khud\s*kushi",
    r"marna\s*chahta", r"marna\s*chahti", r"jaan\s*de\s*(du|dun)", r"want\s*to\s*die",
]
_MEDICAL_RE = re.compile("|".join(_MEDICAL_EMERGENCY), re.IGNORECASE)
_SELF_HARM_RE = re.compile("|".join(_SELF_HARM), re.IGNORECASE)


def check_emergency(text: str) -> str | None:
    """Emergency lage to ready-made reply return karo (LLM ko bulaye bina), warna None."""
    num = settings.emergency_number
    if _SELF_HARM_RE.search(text):
        return (
            "Mujhe aapki bahut fikar hai. Aap akele nahi hain. Kripya abhi kisi apne se baat karein "
            f"ya emergency number {num} par call karein. India mein free mental health helpline "
            "Tele-MANAS: 14416 bhi 24x7 available hai. Main ek appointment assistant hoon, "
            "lekin aapki madad ke liye sahi logon tak pahunchna zaroori hai."
        )
    if _MEDICAL_RE.search(text):
        return (
            "⚠️ Yeh emergency ho sakti hai. Agar yeh abhi ho raha hai ya bahut tez hai, to "
            f"**turant {num} par call karein** ya nazdeeki hospital ke emergency department jayein. "
            "Main medical advice nahi de sakta.\n\n"
            "Agar yeh emergency nahi hai aur aap normal appointment book karna chahte hain, "
            "to bataiye kaunsa doctor chahiye, main madad karunga."
        )
    return None


# ---------- Input validation ----------
def normalize_phone(raw: str) -> str:
    """Indian mobile number ko 10 digits mein badlo, galat ho to ValueError."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise ValueError("Invalid phone number. 10 digit Indian mobile number chahiye (6-9 se shuru).")
    return digits


def clean_name(raw: str) -> str:
    name = re.sub(r"\s+", " ", (raw or "").strip())
    if not (2 <= len(name) <= 60) or not re.fullmatch(r"[^\W\d_]+(?:[ .'\-][^\W\d_]+)*\.?", name):
        raise ValueError("Invalid patient name. Sirf letters use karein (2 se 60 characters).")
    return name


# ---------- Privacy: logs mein phone mask ----------
_PHONE_IN_TEXT = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?([6-9]\d{9})(?!\d)")


def mask_phone_text(text: str) -> str:
    return _PHONE_IN_TEXT.sub(lambda m: "XXXXXX" + m.group(1)[-4:], text)


class PhoneMaskFilter(logging.Filter):
    """Logging filter: koi bhi phone number logs mein poora nahi jaayega."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = mask_phone_text(record.getMessage())
        record.args = ()
        return True
