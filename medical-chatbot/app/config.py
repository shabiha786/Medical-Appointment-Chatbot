"""Saari settings yahin se aati hain (.env se load hoti hain)."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    groq_api_key: str = os.getenv("GROQ_API_KEY", "").strip()
    groq_model: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./clinic.db")
    clinic_name: str = os.getenv("CLINIC_NAME", "CareFirst Clinic")
    emergency_number: str = os.getenv("EMERGENCY_NUMBER", "112")
    history_limit: int = int(os.getenv("HISTORY_LIMIT", "16"))
    max_tool_rounds: int = int(os.getenv("MAX_TOOL_ROUNDS", "5"))
    slot_days_ahead: int = int(os.getenv("SLOT_DAYS_AHEAD", "7"))
    max_message_chars: int = 500
    log_level: str = os.getenv("LOG_LEVEL", "INFO")


settings = Settings()
