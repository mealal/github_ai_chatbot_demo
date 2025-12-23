"""Chat Service main application."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from common.config import get_settings
from common.utils.logging import setup_logging, get_logger
from common.utils.database import MongoDBConnection, RedisConnection

from app.services.llm_client import LLMClient
from app.services.context_builder import ContextBuilder
from app.services.conversation_manager import ConversationManager

settings = get_settings()
logger = get_logger(__name__)

# Global instances
llm_client: LLMClient | None = None
context_builder: ContextBuilder | None = None
conversation_manager: ConversationManager | None = None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager."""
    global llm_client, context_builder, conversation_manager

    # Startup
    setup_logging(
        service_name="chat-service",
        log_level=settings.service.log_level,
        json_format=not settings.service.debug,
    )
    logger.info("Starting Chat Service", port=8005)

    # Initialize connections
    MongoDBConnection.get_client()
    await RedisConnection.get_client()

    # Initialize services
    llm_client = LLMClient()
    context_builder = ContextBuilder()
    conversation_manager = ConversationManager(llm_client, context_builder)

    yield

    # Shutdown
    logger.info("Shutting down Chat Service")
    await MongoDBConnection.close()
    await RedisConnection.close()


app = FastAPI(
    title="Chat Service",
    description="Service for AI-powered code chat",
    version="0.1.0",
    lifespan=lifespan,
)


# Request/Response models
class MessageInput(BaseModel):
    """Message in conversation."""

    role: str
    content: str


class ContextSettings(BaseModel):
    """Context settings for generation."""

    max_results: int = Field(5, ge=1, le=20)
    repositories: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)


class GenerateRequest(BaseModel):
    """Generation request."""

    conversation_id: str
    messages: list[MessageInput]
    context: ContextSettings = Field(default_factory=ContextSettings)
    stream: bool = False


class CitationInfo(BaseModel):
    """Citation information."""

    chunk_id: str
    file_path: str
    repository: str
    start_line: int = 0
    end_line: int = 0
    relevance_score: float = 0.0
    snippet: str | None = None


class GenerateResponse(BaseModel):
    """Generation response."""

    content: str
    citations: list[CitationInfo]
    tokens_used: int


@app.get("/health")
async def health_check() -> dict:
    """Health check endpoint."""
    return {"status": "healthy", "service": "chat-service"}


@app.post("/generate", response_model=GenerateResponse)
async def generate_response(request: GenerateRequest) -> GenerateResponse:
    """Generate a chat response.

    Args:
        request: Generation request.

    Returns:
        Generated response with citations.
    """
    if not conversation_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Conversation manager not initialized",
        )

    logger.info(
        "Generate request",
        conversation_id=request.conversation_id,
        message_count=len(request.messages),
    )

    try:
        # Convert Pydantic models to dicts for the conversation manager
        messages_dict = [msg.model_dump() for msg in request.messages]
        context_dict = request.context.model_dump()

        result = await conversation_manager.generate_response(
            messages=messages_dict,
            context_settings=context_dict,
        )

        return GenerateResponse(
            content=result["content"],
            citations=[
                CitationInfo(
                    chunk_id=c["chunk_id"],
                    file_path=c["file_path"],
                    repository=c["repository"],
                    start_line=c.get("start_line", 0),
                    end_line=c.get("end_line", 0),
                    relevance_score=c.get("relevance_score", 0.0),
                    snippet=c.get("snippet"),
                )
                for c in result.get("citations", [])
            ],
            tokens_used=result.get("tokens_used", 0),
        )

    except Exception as e:
        logger.error("Generation failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Generation failed: {str(e)}",
        )


@app.post("/generate/stream")
async def generate_stream(request: GenerateRequest) -> EventSourceResponse:
    """Generate a streaming chat response.

    Args:
        request: Generation request.

    Returns:
        Server-sent event stream.
    """
    if not conversation_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Conversation manager not initialized",
        )

    # Convert Pydantic models to dicts
    messages_dict = [msg.model_dump() for msg in request.messages]
    context_dict = request.context.model_dump()

    async def event_generator():
        try:
            async for event in conversation_manager.generate_stream(
                messages=messages_dict,
                context_settings=context_dict,
            ):
                yield {
                    "event": event["type"],
                    "data": event.get("data", ""),
                }
        except Exception as e:
            logger.error("Streaming generation failed", error=str(e))
            yield {
                "event": "error",
                "data": str(e),
            }

    return EventSourceResponse(event_generator())


@app.get("/models")
async def get_models() -> dict:
    """Get available LLM models.

    Returns:
        Model information.
    """
    return {
        "provider": settings.llm.provider,
        "model": (
            settings.llm.anthropic_model
            if settings.llm.provider == "anthropic"
            else settings.llm.openai_model
        ),
        "max_tokens": settings.llm.max_tokens,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.service.host,
        port=8005,
        reload=settings.service.debug,
    )
