"""Chat router for conversation management."""

from typing import Annotated
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, status, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from bson import ObjectId
from bson.errors import InvalidId

from common.config import get_settings
from common.models.user import User
from common.models.conversation import Conversation, Message, MessageRole, Citation, ConversationContext
from common.utils.database import get_mongo_database
from common.utils.logging import get_logger

from app.dependencies.auth import get_current_active_user

router = APIRouter()
settings = get_settings()
logger = get_logger(__name__)


def parse_object_id(id_str: str) -> ObjectId:
    """Parse string to ObjectId, raising HTTPException if invalid."""
    try:
        return ObjectId(id_str)
    except InvalidId:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid ID format",
        )


# Request/Response models
class ContextSettings(BaseModel):
    """Context settings for chat."""

    max_results: int = Field(5, ge=1, le=20)
    repositories: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)


class CreateConversationRequest(BaseModel):
    """Create conversation request."""

    context: ContextSettings = Field(default_factory=ContextSettings)


class SendMessageRequest(BaseModel):
    """Send message request."""

    content: str = Field(..., min_length=1, max_length=10000)
    context_settings: ContextSettings | None = None


class CitationResponse(BaseModel):
    """Citation response."""

    chunk_id: str
    file_path: str
    repository: str
    start_line: int
    end_line: int
    relevance_score: float
    snippet: str | None = None


class MessageResponse(BaseModel):
    """Message response."""

    id: str
    role: str
    content: str
    citations: list[CitationResponse]
    timestamp: str


class ConversationResponse(BaseModel):
    """Conversation response."""

    id: str
    session_id: str
    title: str | None
    messages: list[MessageResponse]
    context: ContextSettings
    created_at: str
    updated_at: str


class ConversationListItem(BaseModel):
    """Conversation list item."""

    id: str
    session_id: str
    title: str | None
    message_count: int
    created_at: str
    updated_at: str


class ConversationListResponse(BaseModel):
    """Conversation list response."""

    conversations: list[ConversationListItem]
    total: int
    page: int
    page_size: int


@router.post("/conversations", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    request: CreateConversationRequest,
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> ConversationResponse:
    """Create a new conversation.

    Args:
        request: Conversation creation request.
        current_user: Current authenticated user.

    Returns:
        Created conversation.
    """
    db = get_mongo_database()

    conversation = Conversation(
        _id=str(ObjectId()),
        user_id=current_user.id,
        session_id=str(uuid4()),
        context=ConversationContext(
            repositories=request.context.repositories,
            languages=request.context.languages,
            max_results=request.context.max_results,
        ),
    )

    await db[settings.mongodb.conversations_collection].insert_one(conversation.to_mongo())

    return ConversationResponse(
        id=conversation.id,
        session_id=conversation.session_id,
        title=conversation.title,
        messages=[],
        context=ContextSettings(
            max_results=conversation.context.max_results,
            repositories=conversation.context.repositories,
            languages=conversation.context.languages,
        ),
        created_at=conversation.created_at.isoformat(),
        updated_at=conversation.updated_at.isoformat(),
    )


@router.get("/conversations", response_model=ConversationListResponse)
async def list_conversations(
    current_user: Annotated[User, Depends(get_current_active_user)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> ConversationListResponse:
    """List user's conversations.

    Args:
        current_user: Current authenticated user.
        page: Page number.
        page_size: Items per page.

    Returns:
        Paginated conversation list.
    """
    db = get_mongo_database()
    user_obj_id = parse_object_id(current_user.id)

    query = {"user_id": user_obj_id}
    total = await db[settings.mongodb.conversations_collection].count_documents(query)

    skip = (page - 1) * page_size
    cursor = (
        db[settings.mongodb.conversations_collection]
        .find(query)
        .skip(skip)
        .limit(page_size)
        .sort("updated_at", -1)
    )

    conversations = []
    async for doc in cursor:
        conv = Conversation.from_mongo(doc)
        conversations.append(
            ConversationListItem(
                id=conv.id,
                session_id=conv.session_id,
                title=conv.title,
                message_count=len(conv.messages),
                created_at=conv.created_at.isoformat(),
                updated_at=conv.updated_at.isoformat(),
            )
        )

    return ConversationListResponse(
        conversations=conversations,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(
    conversation_id: str,
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> ConversationResponse:
    """Get conversation by ID.

    Args:
        conversation_id: Conversation ID.
        current_user: Current authenticated user.

    Returns:
        Conversation details.

    Raises:
        HTTPException: If conversation not found.
    """
    db = get_mongo_database()
    conv_obj_id = parse_object_id(conversation_id)
    user_obj_id = parse_object_id(current_user.id)

    doc = await db[settings.mongodb.conversations_collection].find_one(
        {"_id": conv_obj_id, "user_id": user_obj_id}
    )
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )

    conv = Conversation.from_mongo(doc)

    messages = [
        MessageResponse(
            id=msg.id,
            role=msg.role.value,
            content=msg.content,
            citations=[
                CitationResponse(
                    chunk_id=c.chunk_id,
                    file_path=c.file_path,
                    repository=c.repository,
                    start_line=c.start_line,
                    end_line=c.end_line,
                    relevance_score=c.relevance_score,
                    snippet=c.snippet,
                )
                for c in msg.citations
            ],
            timestamp=msg.timestamp.isoformat(),
        )
        for msg in conv.messages
    ]

    return ConversationResponse(
        id=conv.id,
        session_id=conv.session_id,
        title=conv.title,
        messages=messages,
        context=ContextSettings(
            max_results=conv.context.max_results,
            repositories=conv.context.repositories,
            languages=conv.context.languages,
        ),
        created_at=conv.created_at.isoformat(),
        updated_at=conv.updated_at.isoformat(),
    )


@router.post("/conversations/{conversation_id}/messages", response_model=MessageResponse)
async def send_message(
    conversation_id: str,
    request: SendMessageRequest,
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> MessageResponse:
    """Send a message to a conversation.

    Args:
        conversation_id: Conversation ID.
        request: Message content and settings.
        current_user: Current authenticated user.

    Returns:
        Assistant's response message.

    Raises:
        HTTPException: If conversation not found.
    """
    db = get_mongo_database()
    conv_obj_id = parse_object_id(conversation_id)
    user_obj_id = parse_object_id(current_user.id)

    # Get conversation
    doc = await db[settings.mongodb.conversations_collection].find_one(
        {"_id": conv_obj_id, "user_id": user_obj_id}
    )
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )

    conv = Conversation.from_mongo(doc)

    # Add user message
    user_message = conv.add_message(MessageRole.USER, request.content)

    # Update context if provided
    if request.context_settings:
        conv.context.max_results = request.context_settings.max_results
        conv.context.repositories = request.context_settings.repositories
        conv.context.languages = request.context_settings.languages

    # Forward to Chat Service for LLM response
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{settings.service.chat_service_url}/generate",
                json={
                    "conversation_id": conversation_id,
                    "messages": [
                        {"role": m.role.value, "content": m.content}
                        for m in conv.messages
                    ],
                    "context": {
                        "max_results": conv.context.max_results,
                        "repositories": conv.context.repositories,
                        "languages": conv.context.languages,
                    },
                },
                timeout=300.0,  # 5 minutes for LLM generation
            )
            response.raise_for_status()
            result = response.json()

            # Create assistant message with citations
            citations = [
                Citation(
                    chunk_id=c["chunk_id"],
                    file_path=c["file_path"],
                    repository=c["repository"],
                    start_line=c.get("start_line", 0),
                    end_line=c.get("end_line", 0),
                    relevance_score=c.get("relevance_score", 0.0),
                    snippet=c.get("snippet"),
                )
                for c in result.get("citations", [])
            ]

            assistant_message = conv.add_message(
                MessageRole.ASSISTANT,
                result["content"],
                citations=citations,
            )

    except httpx.RequestError as e:
        logger.error("Chat service request failed", error=str(e))
        # Add error message
        assistant_message = conv.add_message(
            MessageRole.ASSISTANT,
            "I apologize, but I'm having trouble connecting to the chat service. Please try again.",
        )
    except httpx.HTTPStatusError as e:
        logger.error("Chat service error", status_code=e.response.status_code)
        assistant_message = conv.add_message(
            MessageRole.ASSISTANT,
            "I encountered an error while processing your request. Please try again.",
        )

    # Update conversation in database
    await db[settings.mongodb.conversations_collection].update_one(
        {"_id": conv_obj_id},
        {
            "$set": {
                "messages": [m.model_dump() for m in conv.messages],
                "title": conv.title,
                "updated_at": conv.updated_at,
                "context": conv.context.model_dump(),
            }
        },
    )

    return MessageResponse(
        id=assistant_message.id,
        role=assistant_message.role.value,
        content=assistant_message.content,
        citations=[
            CitationResponse(
                chunk_id=c.chunk_id,
                file_path=c.file_path,
                repository=c.repository,
                start_line=c.start_line,
                end_line=c.end_line,
                relevance_score=c.relevance_score,
                snippet=c.snippet,
            )
            for c in assistant_message.citations
        ],
        timestamp=assistant_message.timestamp.isoformat(),
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: str,
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> None:
    """Delete a conversation.

    Args:
        conversation_id: Conversation ID.
        current_user: Current authenticated user.

    Raises:
        HTTPException: If conversation not found.
    """
    db = get_mongo_database()
    conv_obj_id = parse_object_id(conversation_id)
    user_obj_id = parse_object_id(current_user.id)

    result = await db[settings.mongodb.conversations_collection].delete_one(
        {"_id": conv_obj_id, "user_id": user_obj_id}
    )

    if result.deleted_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )


@router.websocket("/ws/{conversation_id}")
async def websocket_chat(
    websocket: WebSocket,
    conversation_id: str,
) -> None:
    """WebSocket endpoint for streaming chat responses.

    Args:
        websocket: WebSocket connection.
        conversation_id: Conversation ID.
    """
    await websocket.accept()

    try:
        while True:
            # Receive message from client
            data = await websocket.receive_json()

            # Forward to chat service via WebSocket or SSE
            # For now, send a simple acknowledgment
            await websocket.send_json({
                "type": "message_start",
                "conversation_id": conversation_id,
            })

            # In production, stream from chat service
            await websocket.send_json({
                "type": "content_delta",
                "delta": "Streaming responses will be implemented with the Chat Service.",
            })

            await websocket.send_json({
                "type": "message_complete",
                "message_id": str(uuid4()),
            })

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected", conversation_id=conversation_id)
