
import logging
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.chat_service import (
    ChatService,
    ChatServiceError,
)


logger = logging.getLogger(__name__)

router = APIRouter()


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=10000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=5000)
    conversation_id: Optional[str] = None
    history: list[ChatMessage] = Field(default_factory=list)


class ChatResponse(BaseModel):
    answer: str
    source: str
    conversation_id: str
    sql_query: Optional[str] = None
    data: Optional[dict] = None


@router.post(
    "/chat",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
)
async def chat_endpoint(
    request: ChatRequest,
    db: Session = Depends(get_db),
):
    """
    Process a customer message through the NovaMart chatbot.
    """

    try:
        chat_service = ChatService(db)

        result = await chat_service.process_message(
            question=request.message,
            history=request.history,
            conversation_id=request.conversation_id,
        )

        return ChatResponse(**result)

    except ChatServiceError as exc:
        logger.exception("Chat request failed.")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        logger.exception("Unexpected error in chat endpoint.")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while processing your message.",
        ) from exc
