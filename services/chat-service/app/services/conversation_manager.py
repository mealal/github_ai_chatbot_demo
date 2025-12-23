"""Conversation manager for handling chat interactions."""

from typing import Any, AsyncGenerator

from common.utils.logging import get_logger

from app.services.llm_client import LLMClient
from app.services.context_builder import ContextBuilder

logger = get_logger(__name__)


class ConversationManager:
    """Manager for chat conversations with RAG context."""

    def __init__(
        self,
        llm_client: LLMClient,
        context_builder: ContextBuilder,
    ) -> None:
        """Initialize conversation manager.

        Args:
            llm_client: LLM client instance.
            context_builder: Context builder instance.
        """
        self._llm = llm_client
        self._context = context_builder

    async def generate_response(
        self,
        messages: list[dict[str, str]],
        context_settings: dict[str, Any],
    ) -> dict[str, Any]:
        """Generate a response for a conversation.

        Args:
            messages: Conversation messages.
            context_settings: Context retrieval settings.

        Returns:
            Generated response with citations.
        """
        # Get the latest user message for context search
        user_query = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                user_query = msg.get("content", "")
                break

        if not user_query:
            return {
                "content": "I didn't receive a question. How can I help you?",
                "citations": [],
                "tokens_used": 0,
            }

        # Build context from search results
        context = await self._context.build_context(
            query=user_query,
            context_settings=context_settings,
        )

        # Generate response with context
        result = await self._llm.generate(
            messages=messages,
            system_prompt=context["system_prompt"],
        )

        return {
            "content": result["content"],
            "citations": context["citations"],
            "tokens_used": result.get("tokens_used", 0),
        }

    async def generate_stream(
        self,
        messages: list[dict[str, str]],
        context_settings: dict[str, Any],
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Generate a streaming response for a conversation.

        Args:
            messages: Conversation messages.
            context_settings: Context retrieval settings.

        Yields:
            Stream events.
        """
        # Get the latest user message
        user_query = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                user_query = msg.get("content", "")
                break

        if not user_query:
            yield {
                "type": "content_delta",
                "data": "I didn't receive a question. How can I help you?",
            }
            yield {"type": "message_complete", "data": ""}
            return

        # Build context
        context = await self._context.build_context(
            query=user_query,
            context_settings=context_settings,
        )

        # Send citations first
        for citation in context["citations"]:
            yield {
                "type": "citation",
                "data": citation,
            }

        # Stream the response
        async for event in self._llm.generate_stream(
            messages=messages,
            system_prompt=context["system_prompt"],
        ):
            yield event

    def _optimize_conversation_history(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 4000,
    ) -> list[dict[str, str]]:
        """Optimize conversation history to fit within token limits.

        Args:
            messages: Full conversation history.
            max_tokens: Maximum tokens for history.

        Returns:
            Optimized message list.
        """
        # Simple optimization: keep system message and recent messages
        # More sophisticated implementations could use token counting

        if len(messages) <= 10:
            return messages

        # Keep first (system) and last N messages
        optimized = []

        # Add system message if present
        if messages and messages[0].get("role") == "system":
            optimized.append(messages[0])
            messages = messages[1:]

        # Keep last 8 messages (4 turns)
        optimized.extend(messages[-8:])

        logger.debug(
            "Optimized conversation history",
            original=len(messages),
            optimized=len(optimized),
        )

        return optimized

    async def summarize_code(
        self,
        code: str,
        language: str,
    ) -> str:
        """Generate a summary of a code snippet.

        Args:
            code: Code to summarize.
            language: Programming language.

        Returns:
            Code summary.
        """
        messages = [
            {
                "role": "user",
                "content": f"Please provide a concise summary of what this {language} code does:\n\n```{language}\n{code}\n```",
            }
        ]

        result = await self._llm.generate(
            messages=messages,
            system_prompt="You are a code analysis expert. Provide clear, concise summaries of code functionality.",
        )

        return result["content"]

    async def explain_code(
        self,
        code: str,
        language: str,
        context: str | None = None,
    ) -> str:
        """Generate an explanation of a code snippet.

        Args:
            code: Code to explain.
            language: Programming language.
            context: Optional additional context.

        Returns:
            Code explanation.
        """
        prompt = f"Please explain this {language} code in detail:\n\n```{language}\n{code}\n```"

        if context:
            prompt += f"\n\nAdditional context: {context}"

        messages = [{"role": "user", "content": prompt}]

        result = await self._llm.generate(
            messages=messages,
            system_prompt="You are a code education expert. Provide clear, detailed explanations that help developers understand code.",
        )

        return result["content"]
