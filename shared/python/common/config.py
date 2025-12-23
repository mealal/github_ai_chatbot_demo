"""
Shared configuration module for all microservices.
Uses pydantic-settings for environment variable parsing.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, RedisDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class MongoDBSettings(BaseSettings):
    """MongoDB Atlas connection settings."""

    model_config = SettingsConfigDict(env_prefix="MONGODB_")

    uri: str = Field(..., description="MongoDB Atlas connection URI")
    database: str = Field("epicgames_code_search", description="Database name")

    # Collection names
    repositories_collection: str = "repositories"
    files_collection: str = "files"
    code_chunks_collection: str = "code_chunks"
    conversations_collection: str = "conversations"
    users_collection: str = "users"
    sync_jobs_collection: str = "sync_jobs"


class RedisSettings(BaseSettings):
    """Redis connection settings."""

    model_config = SettingsConfigDict(env_prefix="REDIS_")

    url: RedisDsn = Field("redis://localhost:6379/0", description="Redis connection URL")
    password: str | None = Field(None, description="Redis password")

    # Stream names for message queue
    sync_request_stream: str = "github.sync.request"
    sync_completed_stream: str = "github.sync.completed"
    process_request_stream: str = "code.process.request"
    embedding_request_stream: str = "embedding.request"
    embedding_completed_stream: str = "embedding.completed"


class GitHubSettings(BaseSettings):
    """GitHub API settings."""

    model_config = SettingsConfigDict(env_prefix="GITHUB_")

    token: str = Field(..., description="GitHub personal access token")
    org_name: str = Field("epicgames", description="GitHub organization to index")
    api_base_url: str = Field("https://api.github.com", description="GitHub API base URL")
    rate_limit_buffer: int = Field(100, description="Buffer before hitting rate limit")


class VoyageAISettings(BaseSettings):
    """Voyage AI settings for embeddings and reranking."""

    model_config = SettingsConfigDict(env_prefix="VOYAGE_")

    api_key: str = Field(..., description="Voyage AI API key")
    embedding_model: str = Field("voyage-code-3", description="Embedding model name")
    rerank_model: str = Field("rerank-2", description="Reranking model name")
    embedding_dimensions: int = Field(1024, description="Embedding vector dimensions")
    batch_size: int = Field(128, description="Batch size for embedding requests")
    max_retries: int = Field(3, description="Max retries for API calls")


class SearchSettings(BaseSettings):
    """Hybrid search settings."""

    model_config = SettingsConfigDict(env_prefix="SEARCH_")

    # Index names
    vector_index_name: str = Field("code_vector_index", description="Vector search index name")
    search_index_name: str = Field("code_search_index", description="Atlas Search index name")

    # RRF weights (higher = more influence)
    vector_weight: float = Field(1.0, description="Weight for vector search in RRF")
    text_weight: float = Field(0.8, description="Weight for text search in RRF")

    # Search parameters
    num_candidates_multiplier: int = Field(10, description="Multiplier for numCandidates in vector search")
    default_limit: int = Field(10, description="Default result limit")
    max_limit: int = Field(100, description="Maximum result limit")

    # Reranking
    enable_reranking: bool = Field(True, description="Enable Voyage AI reranking by default")
    rerank_top_k: int = Field(20, description="Number of results to rerank")


class LLMSettings(BaseSettings):
    """LLM provider settings (supports Anthropic, OpenAI, and Ollama)."""

    model_config = SettingsConfigDict(env_prefix="LLM_")

    provider: Literal["anthropic", "openai", "ollama"] = Field("ollama", description="LLM provider")

    # Anthropic settings
    anthropic_api_key: str | None = Field(None, description="Anthropic API key")
    anthropic_model: str = Field("claude-sonnet-4-20250514", description="Anthropic model")

    # OpenAI settings
    openai_api_key: str | None = Field(None, description="OpenAI API key")
    openai_model: str = Field("gpt-4-turbo", description="OpenAI model")

    # Ollama settings
    ollama_base_url: str = Field("http://ollama:11434", description="Ollama server URL")
    ollama_model: str = Field("qwen2.5-coder:7b", description="Ollama model name")

    # Common settings
    max_tokens: int = Field(4096, description="Max tokens for response")
    temperature: float = Field(0.7, description="Temperature for generation")


class JWTSettings(BaseSettings):
    """JWT authentication settings."""

    model_config = SettingsConfigDict(env_prefix="JWT_")

    secret_key: str = Field(..., description="JWT signing secret key")
    algorithm: str = Field("HS256", description="JWT algorithm")
    access_token_expire_minutes: int = Field(15, description="Access token TTL")
    refresh_token_expire_days: int = Field(7, description="Refresh token TTL")


class ServiceSettings(BaseSettings):
    """Base settings for all services."""

    model_config = SettingsConfigDict(env_prefix="SERVICE_")

    name: str = Field("unknown", description="Service name")
    host: str = Field("0.0.0.0", description="Service host")
    port: int = Field(8000, description="Service port")
    debug: bool = Field(False, description="Debug mode")
    log_level: str = Field("INFO", description="Logging level")

    # Service discovery URLs
    api_gateway_url: str = Field("http://api-gateway:8000", description="API Gateway URL")
    github_sync_url: str = Field("http://github-sync-service:8001", description="GitHub Sync URL")
    code_processor_url: str = Field("http://code-processor-service:8002", description="Code Processor URL")
    embedding_service_url: str = Field("http://embedding-service:8003", description="Embedding Service URL")
    search_service_url: str = Field("http://search-service:8004", description="Search Service URL")
    chat_service_url: str = Field("http://chat-service:8005", description="Chat Service URL")
    mcp_server_url: str = Field("http://mcp-server:8006", description="MCP Server URL")


class Settings(BaseSettings):
    """Aggregated settings for the application."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    mongodb: MongoDBSettings = Field(default_factory=MongoDBSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    github: GitHubSettings = Field(default_factory=GitHubSettings)
    voyage: VoyageAISettings = Field(default_factory=VoyageAISettings)
    search: SearchSettings = Field(default_factory=SearchSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    jwt: JWTSettings = Field(default_factory=JWTSettings)
    service: ServiceSettings = Field(default_factory=ServiceSettings)


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
