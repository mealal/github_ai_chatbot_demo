"""LLM client supporting Anthropic, OpenAI, and Ollama."""

from typing import Any, AsyncGenerator

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_core.language_models import BaseChatModel

from common.config import get_settings
from common.utils.logging import get_logger

settings = get_settings()
logger = get_logger(__name__)


class LLMClient:
    """Client for LLM interactions supporting multiple providers."""

    def __init__(self) -> None:
        """Initialize LLM client based on configuration."""
        self._provider = settings.llm.provider
        self._model = self._initialize_model()

    def _initialize_model(self) -> BaseChatModel:
        """Initialize the appropriate LLM model.

        Returns:
            Configured LangChain chat model.
        """
        if self._provider == "anthropic":
            from langchain_anthropic import ChatAnthropic

            logger.info("Initializing Anthropic model", model=settings.llm.anthropic_model)
            return ChatAnthropic(
                model=settings.llm.anthropic_model,
                anthropic_api_key=settings.llm.anthropic_api_key,
                max_tokens=settings.llm.max_tokens,
                temperature=settings.llm.temperature,
            )
        elif self._provider == "ollama":
            from langchain_ollama import ChatOllama

            logger.info(
                "Initializing Ollama model",
                model=settings.llm.ollama_model,
                base_url=settings.llm.ollama_base_url,
            )
            return ChatOllama(
                model=settings.llm.ollama_model,
                base_url=settings.llm.ollama_base_url,
                temperature=settings.llm.temperature,
                timeout=300,  # 5 minutes for generation
            )
        else:
            from langchain_openai import ChatOpenAI

            logger.info("Initializing OpenAI model", model=settings.llm.openai_model)
            return ChatOpenAI(
                model=settings.llm.openai_model,
                openai_api_key=settings.llm.openai_api_key,
                max_tokens=settings.llm.max_tokens,
                temperature=settings.llm.temperature,
            )

    async def generate(
        self,
        messages: list[dict[str, str]],
        system_prompt: str | None = None,
    ) -> dict[str, Any]:
        """Generate a response from the LLM.

        Args:
            messages: List of message dicts with 'role' and 'content'.
            system_prompt: Optional system prompt.

        Returns:
            Generated response with content and token usage.
        """
        # Convert to LangChain message format
        lc_messages = []

        if system_prompt:
            lc_messages.append(SystemMessage(content=system_prompt))

        for msg in messages:
            if msg["role"] == "user":
                lc_messages.append(HumanMessage(content=msg["content"]))
            elif msg["role"] == "assistant":
                lc_messages.append(AIMessage(content=msg["content"]))
            elif msg["role"] == "system":
                lc_messages.append(SystemMessage(content=msg["content"]))

        logger.debug("Generating LLM response", message_count=len(lc_messages))

        try:
            response = await self._model.ainvoke(lc_messages)

            # Extract token usage if available
            tokens_used = 0
            if hasattr(response, "usage_metadata"):
                usage = response.usage_metadata
                tokens_used = usage.get("total_tokens", 0)

            return {
                "content": response.content,
                "tokens_used": tokens_used,
            }

        except Exception as e:
            logger.error("LLM generation failed", error=str(e))
            raise

    async def generate_stream(
        self,
        messages: list[dict[str, str]],
        system_prompt: str | None = None,
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Generate a streaming response from the LLM.

        Args:
            messages: List of message dicts.
            system_prompt: Optional system prompt.

        Yields:
            Stream events with content deltas.
        """
        # Convert to LangChain message format
        lc_messages = []

        if system_prompt:
            lc_messages.append(SystemMessage(content=system_prompt))

        for msg in messages:
            if msg["role"] == "user":
                lc_messages.append(HumanMessage(content=msg["content"]))
            elif msg["role"] == "assistant":
                lc_messages.append(AIMessage(content=msg["content"]))

        logger.debug("Generating streaming LLM response")

        try:
            async for chunk in self._model.astream(lc_messages):
                if hasattr(chunk, "content") and chunk.content:
                    yield {
                        "type": "content_delta",
                        "data": chunk.content,
                    }

            yield {
                "type": "message_complete",
                "data": "",
            }

        except Exception as e:
            logger.error("Streaming generation failed", error=str(e))
            yield {
                "type": "error",
                "data": str(e),
            }

    def get_model_info(self) -> dict[str, str]:
        """Get current model information.

        Returns:
            Model provider and name.
        """
        if self._provider == "anthropic":
            model = settings.llm.anthropic_model
        elif self._provider == "ollama":
            model = settings.llm.ollama_model
        else:
            model = settings.llm.openai_model

        return {
            "provider": self._provider,
            "model": model,
        }
