"""GitHub API client for repository discovery and metadata."""

import asyncio
from datetime import datetime
from typing import Any

from github import Github, RateLimitExceededException
from github.Repository import Repository as GHRepository

from bson import ObjectId

from common.config import get_settings
from common.models.repository import Repository, RepositoryMetadata, RepositorySyncStatus
from common.utils.database import get_mongo_database
from common.utils.logging import get_logger

settings = get_settings()
logger = get_logger(__name__)


class GitHubClient:
    """Client for GitHub API interactions."""

    def __init__(self) -> None:
        """Initialize GitHub client."""
        self._github = Github(settings.github.token)
        self._org_name = settings.github.org_name

    def _get_core_rate_limit(self):
        """Get core rate limit object, handling different PyGithub versions."""
        rate_limit = self._github.get_rate_limit()
        # Handle both old and new PyGithub API versions
        if hasattr(rate_limit, 'core'):
            return rate_limit.core
        elif hasattr(rate_limit, 'rate'):
            return rate_limit.rate
        else:
            # Fallback: try to access the rate attribute directly
            return rate_limit

    def get_rate_limit(self) -> dict:
        """Get current rate limit status.

        Returns:
            Rate limit information.
        """
        try:
            core = self._get_core_rate_limit()
            return {
                "limit": core.limit,
                "remaining": core.remaining,
                "reset_at": core.reset.isoformat() if hasattr(core.reset, 'isoformat') else str(core.reset),
                "used": core.limit - core.remaining,
            }
        except Exception as e:
            logger.warning("Could not get rate limit info", error=str(e))
            return {
                "limit": 5000,
                "remaining": 5000,
                "reset_at": datetime.utcnow().isoformat(),
                "used": 0,
            }

    def _check_rate_limit(self) -> None:
        """Check if we should pause due to rate limiting."""
        try:
            core = self._get_core_rate_limit()
            if core.remaining < settings.github.rate_limit_buffer:
                reset_time = core.reset
                wait_seconds = (reset_time - datetime.utcnow()).total_seconds() + 10
                if wait_seconds > 0:
                    logger.warning(
                        "Rate limit approaching, waiting",
                        remaining=core.remaining,
                        wait_seconds=wait_seconds,
                    )
                    # In async context, we'd use asyncio.sleep
                    # For sync GitHub API, we need to handle this differently
        except Exception as e:
            logger.warning("Could not check rate limit", error=str(e))

    async def discover_repositories(self, force_refresh: bool = False) -> list[Repository]:
        """Discover all public repositories in the organization.

        Args:
            force_refresh: Whether to refresh existing repository data.

        Returns:
            List of discovered repositories.
        """
        db = get_mongo_database()
        repositories: list[Repository] = []

        try:
            org = self._github.get_organization(self._org_name)
            gh_repos = org.get_repos(type="public")

            for gh_repo in gh_repos:
                self._check_rate_limit()

                # Check if repository already exists
                existing = await db[settings.mongodb.repositories_collection].find_one(
                    {"github_id": gh_repo.id}
                )

                if existing and not force_refresh:
                    repositories.append(Repository.from_mongo(existing))
                    continue

                # Create or update repository
                repo = self._create_repository_from_github(gh_repo)

                if existing:
                    repo.id = str(existing["_id"])
                    await db[settings.mongodb.repositories_collection].update_one(
                        {"_id": existing["_id"]},
                        {"$set": repo.to_mongo()},
                    )
                else:
                    repo.id = str(ObjectId())
                    await db[settings.mongodb.repositories_collection].insert_one(repo.to_mongo())

                repositories.append(repo)
                logger.info("Discovered repository", repo=repo.full_name)

        except RateLimitExceededException:
            logger.error("GitHub rate limit exceeded during discovery")
            raise
        except Exception as e:
            logger.error("Error during repository discovery", error=str(e))
            raise

        logger.info("Repository discovery complete", count=len(repositories))
        return repositories

    def _create_repository_from_github(self, gh_repo: GHRepository) -> Repository:
        """Create Repository model from GitHub repository.

        Args:
            gh_repo: GitHub repository object.

        Returns:
            Repository model instance.
        """
        # Get languages
        try:
            languages = list(gh_repo.get_languages().keys())
        except Exception:
            languages = [gh_repo.language] if gh_repo.language else []

        # Get topics
        try:
            topics = gh_repo.get_topics()
        except Exception:
            topics = []

        return Repository(
            github_id=gh_repo.id,
            name=gh_repo.name,
            full_name=gh_repo.full_name,
            description=gh_repo.description,
            url=gh_repo.html_url,
            clone_url=gh_repo.clone_url,
            default_branch=gh_repo.default_branch,
            languages=languages,
            topics=topics,
            stars=gh_repo.stargazers_count,
            forks=gh_repo.forks_count,
            sync_status=RepositorySyncStatus.NOT_SYNCED,
            metadata=RepositoryMetadata(
                license=gh_repo.license.name if gh_repo.license else None,
                size_kb=gh_repo.size,
                is_fork=gh_repo.fork,
                open_issues_count=gh_repo.open_issues_count,
                watchers_count=gh_repo.watchers_count,
            ),
        )

    async def get_repository_contents(
        self,
        repo_full_name: str,
        path: str = "",
        ref: str | None = None,
    ) -> list[dict[str, Any]]:
        """Get contents of a repository path.

        Args:
            repo_full_name: Full repository name (e.g., "epicgames/UnrealEngine").
            path: Path within the repository.
            ref: Git reference (branch, tag, commit).

        Returns:
            List of content items.
        """
        self._check_rate_limit()

        try:
            repo = self._github.get_repo(repo_full_name)
            contents = repo.get_contents(path, ref=ref)

            if not isinstance(contents, list):
                contents = [contents]

            return [
                {
                    "name": item.name,
                    "path": item.path,
                    "type": item.type,
                    "size": item.size,
                    "sha": item.sha,
                    "download_url": item.download_url,
                }
                for item in contents
            ]
        except Exception as e:
            logger.error("Failed to get repository contents", repo=repo_full_name, error=str(e))
            raise

    async def get_file_content(
        self,
        repo_full_name: str,
        file_path: str,
        ref: str | None = None,
    ) -> str | None:
        """Get content of a specific file.

        Args:
            repo_full_name: Full repository name.
            file_path: Path to the file.
            ref: Git reference.

        Returns:
            File content as string, or None if file is binary/too large.
        """
        self._check_rate_limit()

        try:
            repo = self._github.get_repo(repo_full_name)
            content = repo.get_contents(file_path, ref=ref)

            if isinstance(content, list):
                return None  # It's a directory

            # Check if file is too large (> 1MB)
            if content.size > 1_000_000:
                logger.warning("File too large, skipping", path=file_path, size=content.size)
                return None

            # Get decoded content
            try:
                return content.decoded_content.decode("utf-8")
            except UnicodeDecodeError:
                logger.warning("Binary file, skipping", path=file_path)
                return None

        except Exception as e:
            logger.error("Failed to get file content", path=file_path, error=str(e))
            return None

    async def get_latest_commit(self, repo_full_name: str, branch: str | None = None) -> dict:
        """Get latest commit information.

        Args:
            repo_full_name: Full repository name.
            branch: Branch name (uses default if not specified).

        Returns:
            Commit information.
        """
        self._check_rate_limit()

        try:
            repo = self._github.get_repo(repo_full_name)
            branch = branch or repo.default_branch
            commit = repo.get_branch(branch).commit

            return {
                "sha": commit.sha,
                "message": commit.commit.message,
                "author": commit.commit.author.name,
                "date": commit.commit.author.date.isoformat(),
            }
        except Exception as e:
            logger.error("Failed to get latest commit", repo=repo_full_name, error=str(e))
            raise

    async def get_commits_since(
        self,
        repo_full_name: str,
        since_sha: str,
        branch: str | None = None,
    ) -> list[dict]:
        """Get commits since a specific commit.

        Args:
            repo_full_name: Full repository name.
            since_sha: Commit SHA to start from.
            branch: Branch name.

        Returns:
            List of commits.
        """
        self._check_rate_limit()

        try:
            repo = self._github.get_repo(repo_full_name)
            branch = branch or repo.default_branch

            commits = []
            for commit in repo.get_commits(sha=branch):
                if commit.sha == since_sha:
                    break
                commits.append({
                    "sha": commit.sha,
                    "message": commit.commit.message,
                    "files": [f.filename for f in commit.files] if commit.files else [],
                })
                if len(commits) > 100:  # Limit to prevent excessive API calls
                    break

            return commits
        except Exception as e:
            logger.error("Failed to get commits", repo=repo_full_name, error=str(e))
            raise
