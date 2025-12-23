"""Sync manager for orchestrating repository synchronization."""

import asyncio
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

import aiofiles
import httpx
from git import Repo as GitRepo

from bson import ObjectId

from common.config import get_settings
from common.models.repository import Repository, RepositorySyncStatus
from common.models.sync_job import SyncJob, SyncJobStatus
from common.models.file import File, FileMetadata
from common.utils.database import get_mongo_database
from common.utils.hashing import hash_content
from common.utils.logging import get_logger

from app.services.github_client import GitHubClient

settings = get_settings()
logger = get_logger(__name__)

# Concurrency settings
CONCURRENT_FILE_PROCESSING = 10  # Process 10 files in parallel
MAX_RETRIES = 3  # Retry failed HTTP requests
RETRY_DELAY = 1.0  # Base delay for exponential backoff

# File extensions to process
SUPPORTED_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".cpp", ".c", ".h", ".hpp",
    ".cs", ".go", ".rs", ".rb", ".php", ".swift", ".kt", ".scala", ".r",
    ".sql", ".sh", ".bash", ".yaml", ".yml", ".json", ".xml", ".html", ".css",
    ".md", ".rst", ".txt",
}

# Directories to skip
SKIP_DIRECTORIES = {
    ".git", "node_modules", "vendor", "venv", ".venv", "__pycache__",
    "dist", "build", ".cache", ".eggs", "*.egg-info",
}

# Files to skip
SKIP_PATTERNS = {
    ".env", "credentials", "secret", "password", "token", "key",
    ".lock", "package-lock.json", "yarn.lock", "poetry.lock",
}


class SyncManager:
    """Manager for repository synchronization."""

    def __init__(self, github_client: GitHubClient) -> None:
        """Initialize sync manager.

        Args:
            github_client: GitHub API client.
        """
        self._github = github_client
        self._active_jobs: dict[str, asyncio.Task] = {}
        self._http_client: httpx.AsyncClient | None = None

    async def _get_http_client(self) -> httpx.AsyncClient:
        """Get or create a shared HTTP client.

        Returns:
            Shared HTTP client instance.
        """
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(60.0, connect=10.0),
                limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            )
        return self._http_client

    async def _close_http_client(self) -> None:
        """Close the HTTP client if open."""
        if self._http_client and not self._http_client.is_closed:
            await self._http_client.aclose()
            self._http_client = None

    async def start_sync(self, job_id: str, repository_id: str) -> None:
        """Start a sync job.

        Args:
            job_id: Sync job ID.
            repository_id: Repository ID.
        """
        # Start sync in background task
        task = asyncio.create_task(self._run_sync(job_id, repository_id))
        self._active_jobs[job_id] = task

    async def _run_sync(self, job_id: str, repository_id: str) -> None:
        """Run the sync job.

        Args:
            job_id: Sync job ID.
            repository_id: Repository ID.
        """
        db = get_mongo_database()
        temp_dir = None

        try:
            # Convert string IDs to ObjectId for MongoDB queries
            job_obj_id = ObjectId(job_id)
            repo_obj_id = ObjectId(repository_id)

            # Get job and repository
            job_doc = await db[settings.mongodb.sync_jobs_collection].find_one({"_id": job_obj_id})
            repo_doc = await db[settings.mongodb.repositories_collection].find_one({"_id": repo_obj_id})

            if not job_doc or not repo_doc:
                logger.error("Job or repository not found", job_id=job_id, repository_id=repository_id)
                # Mark job as failed if it exists
                if job_doc:
                    await db[settings.mongodb.sync_jobs_collection].update_one(
                        {"_id": job_obj_id},
                        {"$set": {"status": SyncJobStatus.FAILED.value, "error_message": "Repository not found"}},
                    )
                # Update repository status to failed
                await db[settings.mongodb.repositories_collection].update_one(
                    {"_id": repo_obj_id},
                    {"$set": {"sync_status": RepositorySyncStatus.FAILED.value}},
                )
                return

            job = SyncJob.from_mongo(job_doc)
            repo = Repository.from_mongo(repo_doc)

            # Update job status to running
            job.start()
            await self._update_job(db, job)

            # Update repository status
            await db[settings.mongodb.repositories_collection].update_one(
                {"_id": repo_obj_id},
                {"$set": {"sync_status": RepositorySyncStatus.SYNCING.value}},
            )

            # Clone repository to temp directory
            temp_dir = tempfile.mkdtemp(prefix="ai_search_")
            logger.info("Cloning repository", repo=repo.full_name, temp_dir=temp_dir)

            git_repo = GitRepo.clone_from(
                repo.clone_url,
                temp_dir,
                depth=1,  # Shallow clone for efficiency
                branch=repo.default_branch,
            )

            # Get latest commit
            latest_commit = git_repo.head.commit.hexsha

            # Scan files
            files = await self._scan_files(temp_dir, repo)
            job.progress.total_files = len(files)
            await self._update_job(db, job)

            logger.info("Found files to process", count=len(files))

            # Process files in concurrent batches
            processed_files = []
            semaphore = asyncio.Semaphore(CONCURRENT_FILE_PROCESSING)
            progress_lock = asyncio.Lock()

            async def process_single_file(file_info: dict) -> File | None:
                """Process a single file with concurrency control."""
                async with semaphore:
                    try:
                        file_doc = await self._process_file(db, file_info, repo)
                        if file_doc:
                            # Send to code processor service with retry
                            await self._send_to_processor_with_retry(file_doc, file_info["content"])
                            async with progress_lock:
                                job.progress.processed_files += 1
                            return file_doc
                        return None
                    except Exception as e:
                        error_msg = str(e) or repr(e) or type(e).__name__
                        logger.error("Failed to process file", path=file_info["path"], error=error_msg, error_type=type(e).__name__)
                        async with progress_lock:
                            job.progress.failed_files += 1
                        return None

            # Process all files concurrently in batches
            batch_size = CONCURRENT_FILE_PROCESSING * 5  # Process 50 files per batch for progress updates
            for i in range(0, len(files), batch_size):
                batch = files[i:i + batch_size]
                tasks = [process_single_file(file_info) for file_info in batch]
                results = await asyncio.gather(*tasks, return_exceptions=True)

                # Collect successful results
                for result in results:
                    if isinstance(result, File):
                        processed_files.append(result)
                    elif isinstance(result, Exception):
                        logger.error("Unexpected error in file processing", error=str(result))

                # Update progress after each batch
                await self._update_job(db, job)
                logger.info(
                    "Batch progress",
                    processed=job.progress.processed_files,
                    failed=job.progress.failed_files,
                    total=job.progress.total_files,
                    percentage=f"{job.progress_percentage:.1f}%",
                )

            # Check if any files failed - fail the entire sync
            if job.progress.failed_files > 0:
                error_msg = f"Sync completed with {job.progress.failed_files} failed files out of {job.progress.total_files}"
                logger.error(error_msg, job_id=job_id)

                # Mark job as failed
                job.fail(error_msg)
                await self._update_job(db, job)

                # Update repository status to failed
                await db[settings.mongodb.repositories_collection].update_one(
                    {"_id": repo_obj_id},
                    {"$set": {"sync_status": RepositorySyncStatus.FAILED.value}},
                )
                return

            # Trigger batch embedding for all chunks in this repository
            logger.info("Triggering batch embedding for repository", repository_id=repository_id)
            try:
                await self._trigger_batch_embedding(repository_id)
            except Exception as e:
                error_msg = str(e) or repr(e) or type(e).__name__
                logger.error("Batch embedding failed", repository_id=repository_id, error=error_msg, error_type=type(e).__name__)
                # Don't fail the sync, embedding can be retried later
                # Mark job as completed with warning

            # Update repository with results
            await db[settings.mongodb.repositories_collection].update_one(
                {"_id": repo_obj_id},
                {
                    "$set": {
                        "sync_status": RepositorySyncStatus.COMPLETED.value,
                        "last_sync_at": datetime.utcnow(),
                        "last_commit_sha": latest_commit,
                        "file_count": len(processed_files),
                    }
                },
            )

            # Mark job as completed
            job.complete()
            await self._update_job(db, job)

            logger.info(
                "Sync completed",
                job_id=job_id,
                files_processed=job.progress.processed_files,
                files_failed=job.progress.failed_files,
            )

        except Exception as e:
            logger.error("Sync failed", job_id=job_id, error=str(e), exc_info=True)

            # Convert IDs for MongoDB queries (may not be set if error occurred early)
            try:
                job_obj_id = ObjectId(job_id)
                repo_obj_id = ObjectId(repository_id)
            except Exception:
                logger.error("Invalid ObjectId format", job_id=job_id, repository_id=repository_id)
                return

            # Update job status to failed
            job_doc = await db[settings.mongodb.sync_jobs_collection].find_one({"_id": job_obj_id})
            if job_doc:
                job = SyncJob.from_mongo(job_doc)
                job.fail(str(e))
                await self._update_job(db, job)

            # Update repository status
            await db[settings.mongodb.repositories_collection].update_one(
                {"_id": repo_obj_id},
                {"$set": {"sync_status": RepositorySyncStatus.FAILED.value}},
            )

        finally:
            # Cleanup temp directory
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)

            # Close HTTP client
            await self._close_http_client()

            # Remove from active jobs
            self._active_jobs.pop(job_id, None)

    async def _scan_files(self, repo_dir: str, repo: Repository) -> list[dict[str, Any]]:
        """Scan repository for processable files.

        Args:
            repo_dir: Path to cloned repository.
            repo: Repository model.

        Returns:
            List of file information dictionaries.
        """
        files = []
        repo_path = Path(repo_dir)

        for file_path in repo_path.rglob("*"):
            # Skip directories
            if file_path.is_dir():
                continue

            # Check if in skip directory
            relative_path = file_path.relative_to(repo_path)
            if any(skip in str(relative_path) for skip in SKIP_DIRECTORIES):
                continue

            # Check file extension
            if file_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue

            # Check file name patterns
            if any(pattern in file_path.name.lower() for pattern in SKIP_PATTERNS):
                continue

            # Check file size (skip files > 500KB)
            if file_path.stat().st_size > 500_000:
                continue

            # Read file content
            try:
                async with aiofiles.open(file_path, "r", encoding="utf-8") as f:
                    content = await f.read()
            except (UnicodeDecodeError, IOError):
                continue

            files.append({
                "path": str(relative_path),
                "filename": file_path.name,
                "extension": file_path.suffix,
                "size": file_path.stat().st_size,
                "content": content,
            })

        return files

    async def _process_file(
        self,
        db: Any,
        file_info: dict[str, Any],
        repo: Repository,
    ) -> File | None:
        """Process a single file.

        Args:
            db: Database connection.
            file_info: File information dictionary.
            repo: Repository model.

        Returns:
            File model or None if skipped.
        """
        content = file_info["content"]
        content_hash = hash_content(content)

        # Check if file already exists with same hash (repository_id stored as ObjectId)
        repo_obj_id = ObjectId(repo.id)
        existing = await db[settings.mongodb.files_collection].find_one({
            "repository_id": repo_obj_id,
            "path": file_info["path"],
            "content_hash": content_hash,
        })

        if existing:
            return File.from_mongo(existing)

        # Detect language from extension
        language = self._detect_language(file_info["extension"])

        # Create file document
        file_doc = File(
            _id=str(ObjectId()),
            repository_id=repo.id,
            path=file_info["path"],
            filename=file_info["filename"],
            extension=file_info["extension"],
            language=language,
            size_bytes=file_info["size"],
            content_hash=content_hash,
            last_modified_at=datetime.utcnow(),
            commit_sha=repo.last_commit_sha or "",
            metadata=FileMetadata(
                line_count=content.count("\n") + 1,
            ),
        )

        # Upsert file (repository_id stored as ObjectId)
        await db[settings.mongodb.files_collection].update_one(
            {"repository_id": repo_obj_id, "path": file_info["path"]},
            {"$set": file_doc.to_mongo()},
            upsert=True,
        )

        return file_doc

    async def _send_to_processor_with_retry(self, file_doc: File, content: str) -> None:
        """Send file to code processor service with retry logic.

        Args:
            file_doc: File document.
            content: File content.

        Raises:
            Exception: If processing fails after all retries.
        """
        client = await self._get_http_client()
        last_error: Exception | None = None

        for attempt in range(MAX_RETRIES):
            try:
                response = await client.post(
                    f"{settings.service.code_processor_url}/process",
                    json={
                        "file_id": file_doc.id,
                        "repository_id": file_doc.repository_id,
                        "path": file_doc.path,
                        "language": file_doc.language,
                        "content": content,
                    },
                )
                response.raise_for_status()
                return  # Success
            except (httpx.TimeoutException, httpx.ConnectError, httpx.HTTPStatusError) as e:
                last_error = e
                if attempt < MAX_RETRIES - 1:
                    delay = RETRY_DELAY * (2 ** attempt)  # Exponential backoff
                    logger.warning(
                        "Processor request failed, retrying",
                        path=file_doc.path,
                        attempt=attempt + 1,
                        delay=delay,
                        error=str(e),
                    )
                    await asyncio.sleep(delay)

        # All retries failed
        raise last_error or Exception(f"Failed to process {file_doc.path} after {MAX_RETRIES} attempts")

    async def _trigger_batch_embedding(self, repository_id: str) -> None:
        """Trigger batch embedding for all chunks in a repository.

        This calls the embedding service's /reembed endpoint which processes
        all chunks for a repository in efficient batches.

        Args:
            repository_id: Repository ID to embed chunks for.
        """
        client = await self._get_http_client()

        for attempt in range(MAX_RETRIES):
            try:
                response = await client.post(
                    f"{settings.service.embedding_service_url}/reembed",
                    json={"repository_id": repository_id},
                    timeout=300.0,  # 5 minute timeout for batch embedding
                )
                response.raise_for_status()
                result = response.json()
                logger.info(
                    "Batch embedding completed",
                    repository_id=repository_id,
                    processed=result.get("processed", 0),
                    successful=result.get("successful", 0),
                    failed=result.get("failed", 0),
                )
                return
            except (httpx.TimeoutException, httpx.ConnectError, httpx.HTTPStatusError) as e:
                if attempt < MAX_RETRIES - 1:
                    delay = RETRY_DELAY * (2 ** attempt)
                    logger.warning(
                        "Batch embedding failed, retrying",
                        repository_id=repository_id,
                        attempt=attempt + 1,
                        delay=delay,
                        error=str(e),
                    )
                    await asyncio.sleep(delay)
                else:
                    raise

    async def _update_job(self, db: Any, job: SyncJob) -> None:
        """Update job in database.

        Args:
            db: Database connection.
            job: Job model.
        """
        job_obj_id = ObjectId(job.id)
        # Always update the updated_at timestamp for stale job detection
        job.updated_at = datetime.utcnow()
        await db[settings.mongodb.sync_jobs_collection].update_one(
            {"_id": job_obj_id},
            {"$set": job.to_mongo()},
        )

    async def get_job_status(self, job_id: str) -> dict | None:
        """Get job status.

        Args:
            job_id: Job ID.

        Returns:
            Job status dictionary or None.
        """
        db = get_mongo_database()
        job_obj_id = ObjectId(job_id)
        job_doc = await db[settings.mongodb.sync_jobs_collection].find_one({"_id": job_obj_id})

        if not job_doc:
            return None

        job = SyncJob.from_mongo(job_doc)
        return {
            "job_id": job.id,
            "status": job.status.value,
            "progress": {
                "total_files": job.progress.total_files,
                "processed_files": job.progress.processed_files,
                "failed_files": job.progress.failed_files,
                "percentage": job.progress_percentage,
            },
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "completed_at": job.completed_at.isoformat() if job.completed_at else None,
            "duration_seconds": job.duration_seconds,
            "error_message": job.error_message,
        }

    def _detect_language(self, extension: str) -> str:
        """Detect programming language from file extension.

        Args:
            extension: File extension.

        Returns:
            Language name.
        """
        extension_map = {
            ".py": "python",
            ".js": "javascript",
            ".ts": "typescript",
            ".jsx": "javascript",
            ".tsx": "typescript",
            ".java": "java",
            ".cpp": "cpp",
            ".c": "c",
            ".h": "c",
            ".hpp": "cpp",
            ".cs": "csharp",
            ".go": "go",
            ".rs": "rust",
            ".rb": "ruby",
            ".php": "php",
            ".swift": "swift",
            ".kt": "kotlin",
            ".scala": "scala",
            ".r": "r",
            ".sql": "sql",
            ".sh": "bash",
            ".bash": "bash",
            ".yaml": "yaml",
            ".yml": "yaml",
            ".json": "json",
            ".xml": "xml",
            ".html": "html",
            ".css": "css",
            ".md": "markdown",
            ".rst": "rst",
            ".txt": "text",
        }
        return extension_map.get(extension.lower(), "unknown")
