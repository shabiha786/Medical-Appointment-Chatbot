"""Chat memory: store history in the database by session_id."""
import json

from sqlalchemy import delete, select

from app.config import settings
from app.db import SessionLocal
from app.models import Message


def save_message(
    session_id: str,
    role: str,
    content: str | None,
    tool_calls: list | None = None,
    tool_call_id: str | None = None,
) -> None:
    with SessionLocal() as db:
        db.add(
            Message(
                session_id=session_id,
                role=role,
                content=content,
                tool_calls=json.dumps(tool_calls) if tool_calls else None,
                tool_call_id=tool_call_id,
            )
        )
        db.commit()


def load_history(session_id: str, limit: int | None = None) -> list[dict]:
    """Load the last N messages in Groq/OpenAI message format."""
    limit = limit or settings.history_limit
    with SessionLocal() as db:
        rows = list(
            db.scalars(
                select(Message).where(Message.session_id == session_id).order_by(Message.id.desc()).limit(limit)
            )
        )[::-1]

    # A slice may cut between a tool call and its result. Start at the next user message.
    while rows and rows[0].role != "user":
        rows.pop(0)

    out: list[dict] = []
    for r in rows:
        if r.role == "assistant":
            msg: dict = {"role": "assistant", "content": r.content}
            if r.tool_calls:
                msg["tool_calls"] = json.loads(r.tool_calls)
            out.append(msg)
        elif r.role == "tool":
            out.append({"role": "tool", "tool_call_id": r.tool_call_id, "content": r.content or ""})
        else:
            out.append({"role": "user", "content": r.content or ""})
    return out


def visible_history(session_id: str) -> list[Message]:
    """Return only user-visible messages, excluding tool messages."""
    with SessionLocal() as db:
        return list(
            db.scalars(
                select(Message)
                .where(Message.session_id == session_id, Message.role.in_(["user", "assistant"]), Message.content.is_not(None))
                .order_by(Message.id)
            )
        )


def clear_history(session_id: str) -> None:
    with SessionLocal() as db:
        db.execute(delete(Message).where(Message.session_id == session_id))
        db.commit()
