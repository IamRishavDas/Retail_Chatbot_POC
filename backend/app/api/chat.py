from fastapi import APIRouter, Depends
from pydantic import BaseModel
from typing import Optional, List

router = APIRouter()

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None
    history: Optional[List[ChatMessage]] = []

class ChatResponse(BaseModel):
    answer: str
    source: str
    conversation_id: str
    sql_query: Optional[str] = None
    data: Optional[list] = None

@router.post("/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest):
    # Temporary placeholder – we will replace this with real logic next
    return ChatResponse(
        answer="Chat service is under construction. Knowledge base and SQL routing coming next.",
        source="system",
        conversation_id=request.conversation_id or "temp-id"
    )