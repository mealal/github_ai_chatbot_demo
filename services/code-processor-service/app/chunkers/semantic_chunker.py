"""Semantic code chunker that creates meaningful code chunks."""

from typing import Any

import httpx
from bson import ObjectId

from common.config import get_settings
from common.models.code_chunk import CodeChunk, ChunkType, ChunkMetadata
from common.utils.database import get_mongo_database
from common.utils.hashing import hash_content
from common.utils.logging import get_logger

from app.parsers import ParseResult, ParsedNode

settings = get_settings()
logger = get_logger(__name__)

# Maximum chunk size in characters
MAX_CHUNK_SIZE = 8000
# Minimum chunk size to avoid very small chunks
MIN_CHUNK_SIZE = 100
# Overlap between chunks for context
CHUNK_OVERLAP = 200


class SemanticChunker:
    """Chunker that creates semantically meaningful code chunks."""

    async def create_chunks(
        self,
        file_id: str,
        repository_id: str,
        file_path: str,
        language: str,
        content: str,
        parse_result: ParseResult | None = None,
    ) -> list[CodeChunk]:
        """Create code chunks from a file.

        Args:
            file_id: File ID.
            repository_id: Repository ID.
            file_path: File path in repository.
            language: Programming language.
            content: File content.
            parse_result: Optional parse result from Tree-sitter.

        Returns:
            List of created chunks.
        """
        chunks: list[CodeChunk] = []

        if parse_result and parse_result.nodes:
            # Use semantic chunking based on parse result
            chunks = await self._create_semantic_chunks(
                file_id, repository_id, file_path, language, content, parse_result
            )
        else:
            # Fall back to line-based chunking
            chunks = await self._create_line_chunks(
                file_id, repository_id, file_path, language, content
            )

        # Store chunks in database
        if chunks:
            await self._store_chunks(chunks)
            # Send chunks to embedding service
            await self._send_to_embedding_service(chunks)

        return chunks

    async def _create_semantic_chunks(
        self,
        file_id: str,
        repository_id: str,
        file_path: str,
        language: str,
        content: str,
        parse_result: ParseResult,
    ) -> list[CodeChunk]:
        """Create chunks based on semantic code structure.

        Args:
            file_id: File ID.
            repository_id: Repository ID.
            file_path: File path.
            language: Programming language.
            content: File content.
            parse_result: Parse result with AST nodes.

        Returns:
            List of code chunks.
        """
        chunks: list[CodeChunk] = []
        lines = content.split("\n")

        for node in parse_result.nodes:
            chunk = self._create_chunk_from_node(
                node, file_id, repository_id, file_path, language, lines
            )
            if chunk:
                chunks.append(chunk)

            # Process child nodes (methods in classes)
            if node.children:
                for child in node.children:
                    child_chunk = self._create_chunk_from_node(
                        child, file_id, repository_id, file_path, language, lines,
                        parent_name=node.name
                    )
                    if child_chunk:
                        chunks.append(child_chunk)

        # If no chunks were created from nodes, create a module-level chunk
        if not chunks:
            chunk = self._create_module_chunk(
                file_id, repository_id, file_path, language, content, parse_result.imports
            )
            if chunk:
                chunks.append(chunk)

        return chunks

    def _create_chunk_from_node(
        self,
        node: ParsedNode,
        file_id: str,
        repository_id: str,
        file_path: str,
        language: str,
        lines: list[str],
        parent_name: str | None = None,
    ) -> CodeChunk | None:
        """Create a chunk from a parsed node.

        Args:
            node: Parsed AST node.
            file_id: File ID.
            repository_id: Repository ID.
            file_path: File path.
            language: Programming language.
            lines: Source code lines.
            parent_name: Parent class/module name.

        Returns:
            CodeChunk or None if too small.
        """
        # Extract content for this node
        start_idx = node.start_line - 1
        end_idx = node.end_line
        chunk_lines = lines[start_idx:end_idx]
        chunk_content = "\n".join(chunk_lines)

        # Skip very small chunks
        if len(chunk_content) < MIN_CHUNK_SIZE:
            return None

        # Handle chunks that are too large
        if len(chunk_content) > MAX_CHUNK_SIZE:
            # For now, truncate. Could implement sub-chunking later.
            chunk_content = chunk_content[:MAX_CHUNK_SIZE]

        # Determine chunk type
        chunk_type = self._map_node_type(node.node_type)

        # Create content hash for deduplication
        content_hash = hash_content(chunk_content)

        return CodeChunk(
            _id=str(ObjectId()),
            file_id=file_id,
            repository_id=repository_id,
            chunk_type=chunk_type,
            name=node.name,
            content=chunk_content,
            content_hash=content_hash,
            start_line=node.start_line,
            end_line=node.end_line,
            language=language,
            metadata=ChunkMetadata(
                file_path=file_path,
                repository_name="",  # Will be populated later
                signature=node.signature,
                docstring=node.docstring,
                parent_name=parent_name,
            ),
        )

    def _create_module_chunk(
        self,
        file_id: str,
        repository_id: str,
        file_path: str,
        language: str,
        content: str,
        imports: list[str],
    ) -> CodeChunk | None:
        """Create a module-level chunk for the entire file.

        Args:
            file_id: File ID.
            repository_id: Repository ID.
            file_path: File path.
            language: Programming language.
            content: File content.
            imports: Import statements.

        Returns:
            CodeChunk or None if too small.
        """
        if len(content) < MIN_CHUNK_SIZE:
            return None

        # Truncate if too large
        chunk_content = content[:MAX_CHUNK_SIZE] if len(content) > MAX_CHUNK_SIZE else content

        line_count = content.count("\n") + 1
        content_hash = hash_content(chunk_content)

        return CodeChunk(
            _id=str(ObjectId()),
            file_id=file_id,
            repository_id=repository_id,
            chunk_type=ChunkType.MODULE,
            name=file_path.split("/")[-1],  # Use filename as name
            content=chunk_content,
            content_hash=content_hash,
            start_line=1,
            end_line=line_count,
            language=language,
            metadata=ChunkMetadata(
                file_path=file_path,
                repository_name="",
                dependencies=imports,
            ),
        )

    async def _create_line_chunks(
        self,
        file_id: str,
        repository_id: str,
        file_path: str,
        language: str,
        content: str,
    ) -> list[CodeChunk]:
        """Create chunks based on line count when parsing fails.

        Args:
            file_id: File ID.
            repository_id: Repository ID.
            file_path: File path.
            language: Programming language.
            content: File content.

        Returns:
            List of code chunks.
        """
        chunks: list[CodeChunk] = []
        lines = content.split("\n")
        total_lines = len(lines)

        # Calculate chunk size in lines (aiming for ~4000 chars per chunk)
        avg_line_length = len(content) / max(total_lines, 1)
        lines_per_chunk = max(10, int(4000 / max(avg_line_length, 1)))
        overlap_lines = max(2, int(lines_per_chunk * 0.1))

        start_line = 0
        while start_line < total_lines:
            end_line = min(start_line + lines_per_chunk, total_lines)
            chunk_lines = lines[start_line:end_line]
            chunk_content = "\n".join(chunk_lines)

            if len(chunk_content) >= MIN_CHUNK_SIZE:
                content_hash = hash_content(chunk_content)

                chunk = CodeChunk(
                    _id=str(ObjectId()),
                    file_id=file_id,
                    repository_id=repository_id,
                    chunk_type=ChunkType.BLOCK,
                    name=f"{file_path.split('/')[-1]}:{start_line + 1}-{end_line}",
                    content=chunk_content,
                    content_hash=content_hash,
                    start_line=start_line + 1,
                    end_line=end_line,
                    language=language,
                    metadata=ChunkMetadata(
                        file_path=file_path,
                        repository_name="",
                    ),
                )
                chunks.append(chunk)

            # Move to next chunk with overlap
            start_line = end_line - overlap_lines
            if start_line >= total_lines - overlap_lines:
                break

        return chunks

    def _map_node_type(self, node_type: str) -> ChunkType:
        """Map parsed node type to ChunkType.

        Args:
            node_type: Node type from parser.

        Returns:
            Corresponding ChunkType.
        """
        mapping = {
            "function": ChunkType.FUNCTION,
            "method": ChunkType.FUNCTION,
            "class": ChunkType.CLASS,
            "module": ChunkType.MODULE,
        }
        return mapping.get(node_type, ChunkType.BLOCK)

    async def _store_chunks(self, chunks: list[CodeChunk]) -> None:
        """Store chunks in MongoDB.

        Args:
            chunks: List of chunks to store.
        """
        db = get_mongo_database()

        for chunk in chunks:
            # Get mongo doc and remove _id for update (can't modify _id on existing docs)
            mongo_doc = chunk.to_mongo()
            chunk_id = mongo_doc.pop("_id", None)

            # Upsert based on content hash to avoid duplicates
            await db[settings.mongodb.code_chunks_collection].update_one(
                {"content_hash": chunk.content_hash},
                {
                    "$set": mongo_doc,
                    "$setOnInsert": {"_id": chunk_id} if chunk_id else {},
                },
                upsert=True,
            )

        logger.info("Stored chunks", count=len(chunks))

    async def _send_to_embedding_service(self, chunks: list[CodeChunk]) -> None:
        """Send chunks to embedding service for vectorization.

        Note: This is now a no-op. Embedding is handled by the sync manager
        in batches after all files are processed for better performance.
        The method is kept for backward compatibility.

        Args:
            chunks: List of chunks to embed.
        """
        # Embedding is now done in batches by the sync manager after all files are processed.
        # This avoids making an HTTP call for every single file, which was causing slowdowns.
        logger.debug("Skipping per-file embedding, will be batched by sync manager", chunk_count=len(chunks))
