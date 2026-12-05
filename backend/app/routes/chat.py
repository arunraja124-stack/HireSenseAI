import logging
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.services.chat_store import chat_store
from app.services.gemini_service import GeminiServiceError, generate_reply


router = APIRouter(prefix="/api/chat", tags=["Career Assistant"])
logger = logging.getLogger(__name__)


class ChatMessageRequest(BaseModel):
    conversation_id: UUID
    message: str = Field(min_length=1, max_length=2000)

    @field_validator("message")
    @classmethod
    def message_must_not_be_blank(cls, message: str) -> str:
        message = message.strip()
        if not message:
            raise ValueError("Message cannot be blank")
        return message


def _conversation_id_or_404(conversation_id: UUID | str) -> str:
    try:
        return str(UUID(str(conversation_id)))
    except (ValueError, AttributeError):
        raise HTTPException(status_code=422, detail="Invalid conversation ID")


@router.post("/message")
async def send_chat_message(request: ChatMessageRequest):
    conversation_id = str(request.conversation_id)
    if not (settings.GEMINI_API_KEY or "").strip():
        raise HTTPException(
            status_code=503,
            detail="Career chat is not configured yet. Set GEMINI_API_KEY in backend/.env.",
        )

    try:
        chat_store.append_message(conversation_id, "user", request.message)
        messages = chat_store.list_messages(
            conversation_id,
            limit=20,
        )
        analysis_context = chat_store.latest_analysis_context()
        answer = await run_in_threadpool(
            generate_reply,
            messages,
            analysis_context,
        )
        assistant_message = chat_store.append_message(
            conversation_id,
            "assistant",
            answer,
        )
        return {
            "conversation_id": conversation_id,
            "user_message": messages[-1],
            "assistant_message": assistant_message,
            "analysis_context_available": analysis_context is not None,
        }
    except GeminiServiceError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message)
    except Exception:
        logger.exception("Career chat request failed")
        raise HTTPException(
            status_code=503,
            detail="Career chat is temporarily unavailable.",
        )


@router.get("/history")
def get_chat_history(conversation_id: UUID = Query(...)):
    normalized_id = _conversation_id_or_404(conversation_id)
    try:
        return {
            "conversation_id": normalized_id,
            "messages": chat_store.list_messages(normalized_id, limit=100),
        }
    except Exception:
        logger.exception("Unable to read career chat history")
        raise HTTPException(
            status_code=503,
            detail="Career chat history is temporarily unavailable.",
        )


@router.delete("/history")
def clear_chat_history(conversation_id: UUID = Query(...)):
    normalized_id = _conversation_id_or_404(conversation_id)
    try:
        deleted_count = chat_store.clear(normalized_id)
        return {
            "success": True,
            "conversation_id": normalized_id,
            "deleted_messages": deleted_count,
        }
    except Exception:
        logger.exception("Unable to clear career chat history")
        raise HTTPException(
            status_code=503,
            detail="Career chat history is temporarily unavailable.",
        )
