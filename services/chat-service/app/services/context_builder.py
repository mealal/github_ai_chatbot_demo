"""Context builder for RAG-based chat responses."""

from typing import Any

import httpx

from common.config import get_settings
from common.utils.logging import get_logger

settings = get_settings()
logger = get_logger(__name__)

# System prompt template
SYSTEM_PROMPT = """You are an expert code assistant helping users understand and work with the Epic Games codebase. You have access to code from various Epic Games public repositories.

When answering questions:
1. Reference specific code files and line numbers when relevant
2. Explain code concepts clearly and concisely
3. Provide code examples when helpful
4. If you're unsure about something, say so rather than guessing
5. When referencing code from the search results, cite the source

The following code snippets are relevant to the user's question:

{context}

Use the above context to help answer the user's question. If the context doesn't contain relevant information, you can still answer based on your general knowledge, but mention that you don't have specific code references for your answer."""

# System prompt when no repositories are synced
NO_REPOS_SYSTEM_PROMPT = """You are a code assistant for the Epic Games codebase search system. However, NO REPOSITORIES HAVE BEEN SYNCED YET.

CRITICAL: You MUST inform the user that they need to sync repositories before you can answer questions about code. Do NOT attempt to answer code-related questions with general knowledge.

Your response MUST include these instructions:
1. Explain that no repositories have been indexed yet
2. Tell the user to go to the "Repositories" tab in the sidebar
3. Instruct them to click "Discover Repositories" to find available repositories
4. Tell them to select repositories and click "Sync" to index the code

Only after repositories are synced will you be able to search the actual codebase and provide specific code references.

If the user asks about general programming concepts unrelated to specific repositories, you may help. But for any questions about specific code, repositories, or implementations, you MUST first tell them to sync repositories."""


class ContextBuilder:
    """Builder for constructing context from search results."""

    def __init__(self) -> None:
        """Initialize context builder."""
        self._max_context_length = 12000  # Characters to include in context

    async def build_context(
        self,
        query: str,
        context_settings: dict[str, Any],
    ) -> dict[str, Any]:
        """Build context for LLM from search results.

        Args:
            query: User's query.
            context_settings: Context configuration.

        Returns:
            Context with search results and citations.
        """
        # Search for relevant code
        search_results = await self._search_code(query, context_settings)

        logger.debug("Search results", result_count=len(search_results) if search_results else 0)

        if not search_results:
            # Check if this is due to no repos being synced vs just no relevant results
            has_repos = await self._check_repos_exist()
            logger.info("No search results, checking if repos exist", has_repos=has_repos)
            if not has_repos:
                logger.info("No repos synced, using NO_REPOS_SYSTEM_PROMPT")
                return {
                    "context_text": "",
                    "citations": [],
                    "system_prompt": NO_REPOS_SYSTEM_PROMPT,
                }
            return {
                "context_text": "",
                "citations": [],
                "system_prompt": SYSTEM_PROMPT.format(context="No relevant code found for this query."),
            }

        # Format context and extract citations
        context_text, citations = self._format_search_results(search_results)

        # Build system prompt
        system_prompt = SYSTEM_PROMPT.format(context=context_text)

        return {
            "context_text": context_text,
            "citations": citations,
            "system_prompt": system_prompt,
        }

    async def _check_repos_exist(self) -> bool:
        """Check if any repositories have been synced.

        Returns:
            True if at least one repository exists with synced code.
        """
        try:
            from common.utils.database import get_mongo_database

            db = get_mongo_database()
            # Check if code_chunks collection has any documents
            collection_name = settings.mongodb.code_chunks_collection
            logger.debug("Checking for code chunks", collection=collection_name)
            count = await db[collection_name].count_documents({}, limit=1)
            logger.debug("Code chunks count", count=count)
            return count > 0
        except Exception as e:
            logger.warning("Failed to check repository status", error=str(e), exc_info=True)
            # Default to assuming repos exist to avoid false positives
            return True

    async def _search_code(
        self,
        query: str,
        context_settings: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """Search for relevant code.

        Args:
            query: Search query.
            context_settings: Context settings.

        Returns:
            List of search results.
        """
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{settings.service.search_service_url}/search",
                    json={
                        "query": query,
                        "search_type": "hybrid",
                        "filters": {
                            "repositories": context_settings.get("repositories", []),
                            "languages": context_settings.get("languages", []),
                        },
                        "limit": context_settings.get("max_results", 5),
                        "rerank": True,
                    },
                    timeout=30.0,
                )
                response.raise_for_status()
                return response.json().get("results", [])

        except Exception as e:
            logger.error("Search failed during context building", error=str(e))
            return []

    def _format_search_results(
        self,
        results: list[dict[str, Any]],
    ) -> tuple[str, list[dict[str, Any]]]:
        """Format search results into context text.

        Args:
            results: Search results.

        Returns:
            Tuple of (context_text, citations).
        """
        context_parts = []
        citations = []
        total_length = 0

        for i, result in enumerate(results, 1):
            # Build citation
            citation = {
                "chunk_id": result.get("chunk_id", ""),
                "file_path": result.get("file_path", ""),
                "repository": result.get("repository", ""),
                "start_line": result.get("start_line", 0),
                "end_line": result.get("end_line", 0),
                "relevance_score": result.get("score", 0.0),
                "snippet": result.get("content", "")[:200],
            }
            citations.append(citation)

            # Build context entry
            file_path = result.get("file_path", "unknown")
            repo = result.get("repository", "unknown")
            language = result.get("language", "")
            start_line = result.get("start_line", 0)
            end_line = result.get("end_line", 0)
            content = result.get("content", "")
            name = result.get("name", "")
            chunk_type = result.get("chunk_type", "code")

            # Format the context entry
            header = f"[{i}] {repo}/{file_path}"
            if name:
                header += f" - {name}"
            header += f" (lines {start_line}-{end_line})"

            entry = f"""---
{header}
```{language}
{content}
```
"""

            # Check if we're exceeding context limit
            if total_length + len(entry) > self._max_context_length:
                # Truncate content to fit
                available = self._max_context_length - total_length - 200
                if available > 500:
                    truncated_content = content[:available] + "\n... [truncated]"
                    entry = f"""---
{header}
```{language}
{truncated_content}
```
"""
                    context_parts.append(entry)
                break

            context_parts.append(entry)
            total_length += len(entry)

        return "\n".join(context_parts), citations

    def get_max_context_length(self) -> int:
        """Get maximum context length.

        Returns:
            Maximum context length in characters.
        """
        return self._max_context_length

    def set_max_context_length(self, length: int) -> None:
        """Set maximum context length.

        Args:
            length: New maximum length.
        """
        self._max_context_length = length
