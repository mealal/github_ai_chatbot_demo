"""Code Processor Service main application."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field

from common.config import get_settings
from common.utils.logging import setup_logging, get_logger
from common.utils.database import MongoDBConnection, RedisConnection

from app.parsers import get_parser
from app.chunkers.semantic_chunker import SemanticChunker

settings = get_settings()
logger = get_logger(__name__)

# Global chunker instance
chunker: SemanticChunker | None = None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager."""
    global chunker

    # Startup
    setup_logging(
        service_name="code-processor-service",
        log_level=settings.service.log_level,
        json_format=not settings.service.debug,
    )
    logger.info("Starting Code Processor Service", port=8002)

    # Initialize connections
    MongoDBConnection.get_client()
    await RedisConnection.get_client()

    # Initialize chunker
    chunker = SemanticChunker()

    yield

    # Shutdown
    logger.info("Shutting down Code Processor Service")
    await MongoDBConnection.close()
    await RedisConnection.close()


app = FastAPI(
    title="Code Processor Service",
    description="Service for parsing and chunking code files",
    version="0.1.0",
    lifespan=lifespan,
)


# Request/Response models
class ProcessRequest(BaseModel):
    """File processing request."""

    file_id: str
    repository_id: str
    path: str
    language: str
    content: str


class ChunkInfo(BaseModel):
    """Chunk information in response."""

    chunk_id: str
    chunk_type: str
    name: str | None = None
    start_line: int
    end_line: int
    content_preview: str = Field(..., max_length=200)


class ProcessResponse(BaseModel):
    """Processing response."""

    file_id: str
    chunks_created: int
    chunks: list[ChunkInfo]


@app.get("/health")
async def health_check() -> dict:
    """Health check endpoint."""
    return {"status": "healthy", "service": "code-processor-service"}


@app.post("/process", response_model=ProcessResponse)
async def process_file(request: ProcessRequest) -> ProcessResponse:
    """Process a code file and create chunks.

    Args:
        request: File processing request.

    Returns:
        Processing results with chunk information.
    """
    if not chunker:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Chunker not initialized",
        )

    logger.info(
        "Processing file",
        file_id=request.file_id,
        language=request.language,
        path=request.path,
    )

    try:
        # Get appropriate parser for the language
        parser = get_parser(request.language)

        # Parse the code
        if parser:
            parse_result = parser.parse(request.content)
        else:
            parse_result = None

        # Create chunks
        chunks = await chunker.create_chunks(
            file_id=request.file_id,
            repository_id=request.repository_id,
            file_path=request.path,
            language=request.language,
            content=request.content,
            parse_result=parse_result,
        )

        logger.info(
            "File processed",
            file_id=request.file_id,
            chunks_created=len(chunks),
        )

        return ProcessResponse(
            file_id=request.file_id,
            chunks_created=len(chunks),
            chunks=[
                ChunkInfo(
                    chunk_id=chunk.id,
                    chunk_type=chunk.chunk_type.value,
                    name=chunk.name,
                    start_line=chunk.start_line,
                    end_line=chunk.end_line,
                    content_preview=chunk.content[:200] if chunk.content else "",
                )
                for chunk in chunks
            ],
        )

    except Exception as e:
        logger.error("File processing failed", file_id=request.file_id, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Processing failed: {str(e)}",
        )


@app.get("/languages")
async def get_supported_languages() -> dict:
    """Get list of supported programming languages.

    Returns:
        Supported languages and their extensions.
    """
    return {
        "languages": {
            "python": [".py"],
            "javascript": [".js", ".jsx"],
            "typescript": [".ts", ".tsx"],
            "cpp": [".cpp", ".hpp", ".cc", ".cxx"],
            "c": [".c", ".h"],
            "java": [".java"],
            "go": [".go"],
            "rust": [".rs"],
            "csharp": [".cs"],
            "ruby": [".rb"],
            "php": [".php"],
        }
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.service.host,
        port=8002,
        reload=settings.service.debug,
    )
