# AI Search Common Library

Shared Python library containing common models, utilities, and configuration for all AI Search microservices.

## Installation

```bash
# Install in development mode
pip install -e .

# Or as a dependency in pyproject.toml
dependencies = [
    "common @ file:///${PROJECT_ROOT}/../../shared/python",
]
```

## Components

### Configuration (`common.config`)

Centralized configuration using pydantic-settings with environment variable support.

```python
from common.config import get_settings

settings = get_settings()

# Access configuration sections
print(settings.mongodb.uri)
print(settings.github.token)
print(settings.llm.provider)
```

**Configuration Sections**:

| Section | Prefix | Description |
|---------|--------|-------------|
| `mongodb` | `MONGODB_` | MongoDB Atlas connection |
| `redis` | `REDIS_` | Redis connection and streams |
| `github` | `GITHUB_` | GitHub API settings |
| `voyage` | `VOYAGE_` | Voyage AI embeddings |
| `search` | `SEARCH_` | Search parameters |
| `llm` | `LLM_` | LLM provider settings |
| `jwt` | `JWT_` | Authentication settings |
| `service` | `SERVICE_` | Service discovery URLs |

### Models (`common.models`)

Pydantic models for MongoDB documents with serialization helpers.

#### Repository

```python
from common.models.repository import Repository, RepositorySyncStatus

repo = Repository(
    _id="...",
    name="UnrealEngine",
    full_name="EpicGames/UnrealEngine",
    sync_status=RepositorySyncStatus.COMPLETED,
)

# Convert to MongoDB format
mongo_doc = repo.to_mongo()  # _id becomes ObjectId

# Create from MongoDB document
repo = Repository.from_mongo(mongo_doc)  # ObjectId becomes string
```

#### CodeChunk

```python
from common.models.code_chunk import CodeChunk, ChunkType, ChunkMetadata

chunk = CodeChunk(
    _id="...",
    file_id="...",
    repository_id="...",
    chunk_type=ChunkType.FUNCTION,
    name="authenticate_user",
    content="def authenticate_user(...):\n    ...",
    start_line=45,
    end_line=78,
    language="python",
    embedding=[0.1, 0.2, ...],  # 1024 dimensions
    metadata=ChunkMetadata(
        file_path="src/auth.py",
        signature="def authenticate_user(username: str, password: str) -> bool",
        docstring="Authenticate a user with credentials.",
    ),
)
```

#### Conversation

```python
from common.models.conversation import Conversation, Message, MessageRole, Citation

conv = Conversation(
    _id="...",
    user_id="...",
    session_id="...",
)

# Add messages
conv.add_message(MessageRole.USER, "How does auth work?")
conv.add_message(
    MessageRole.ASSISTANT,
    "Authentication uses JWT tokens...",
    citations=[Citation(chunk_id="...", file_path="auth.py", ...)]
)
```

#### User

```python
from common.models.user import User, UserRole

user = User(
    _id="...",
    email="user@example.com",
    name="John Doe",
    password_hash="...",
    role=UserRole.USER,
)

# API key management
api_key = user.add_api_key("My Integration", key_hash, prefix, ["read"])
user.revoke_api_key(key_id)
```

#### SyncJob

```python
from common.models.sync_job import SyncJob, SyncJobStatus, SyncJobType

job = SyncJob(
    _id="...",
    repository_id="...",
    job_type=SyncJobType.FULL,
)

job.start()
job.progress.total_files = 100
job.progress.processed_files = 50
print(job.progress_percentage)  # 50.0
job.complete()
```

**SyncJob Fields**:

| Field | Type | Description |
|-------|------|-------------|
| `status` | `SyncJobStatus` | Job state (pending, running, completed, failed) |
| `progress` | `SyncProgress` | Progress tracking (total/processed/failed files) |
| `created_at` | `datetime` | Job creation timestamp |
| `updated_at` | `datetime` | Last progress update timestamp (for stale detection) |
| `started_at` | `datetime` | When job started running |
| `completed_at` | `datetime` | When job finished |

The `updated_at` field is used by the GitHub Sync Service for stale job detection. Jobs without progress updates for 3 minutes are automatically marked as failed.

#### File

```python
from common.models.file import File, FileMetadata

file = File(
    _id="...",
    repository_id="...",
    path="src/main.py",
    filename="main.py",
    extension=".py",
    language="python",
    size_bytes=4521,
    content_hash="sha256:...",
    metadata=FileMetadata(line_count=156),
)
```

### Utilities (`common.utils`)

#### Database (`common.utils.database`)

MongoDB and Redis connection management.

```python
from common.utils.database import (
    get_mongo_database,
    MongoDBConnection,
    RedisConnection,
)

# Get MongoDB database (async)
db = get_mongo_database()
users = await db.users.find_one({"email": "..."})

# Connection lifecycle (in FastAPI lifespan)
@asynccontextmanager
async def lifespan(app):
    MongoDBConnection.get_client()
    await RedisConnection.get_client()
    yield
    await MongoDBConnection.close()
    await RedisConnection.close()
```

#### Logging (`common.utils.logging`)

Structured logging with structlog.

```python
from common.utils.logging import setup_logging, get_logger

# Setup once at startup
setup_logging(
    service_name="api-gateway",
    log_level="INFO",
    json_format=True,  # JSON for production
)

# Get logger
logger = get_logger(__name__)

# Structured logging
logger.info("Request received", method="POST", path="/search")
logger.error("Database error", error=str(e), query=query)
```

#### Hashing (`common.utils.hashing`)

Password and content hashing utilities.

```python
from common.utils.hashing import (
    hash_password,
    verify_password,
    hash_content,
    generate_api_key,
)

# Password hashing (bcrypt)
hashed = hash_password("mypassword")
is_valid = verify_password("mypassword", hashed)

# Content hashing (SHA-256)
content_hash = hash_content("file content here")

# API key generation
full_key, key_hash, prefix = generate_api_key()
# full_key: "ask_live_abc123..." (show once)
# key_hash: stored in database
# prefix: "ask_live_abc" (for identification)
```

## Model Serialization

All models support MongoDB ObjectId serialization:

```python
# Model has string IDs for Pydantic
repo = Repository(_id="507f1f77bcf86cd799439011", ...)

# to_mongo() converts to ObjectId for storage
mongo_doc = repo.to_mongo()
# {"_id": ObjectId("507f1f77bcf86cd799439011"), ...}

# from_mongo() converts back to string
repo = Repository.from_mongo(mongo_doc)
# repo.id == "507f1f77bcf86cd799439011"
```

## Environment Variables

All configuration is loaded from environment variables. See [Configuration Reference](../../docs/deployment/CONFIGURATION.md) for complete list.

**Required variables**:

```bash
MONGODB_URI=mongodb+srv://...
GITHUB_TOKEN=github_pat_...
VOYAGE_API_KEY=pa-...
JWT_SECRET_KEY=...
```

## Project Structure

```
shared/python/
├── common/
│   ├── __init__.py
│   ├── config.py              # Configuration with pydantic-settings
│   ├── models/
│   │   ├── __init__.py
│   │   ├── repository.py      # Repository model
│   │   ├── file.py            # File model
│   │   ├── code_chunk.py      # CodeChunk with embeddings
│   │   ├── conversation.py    # Conversation and Message
│   │   ├── user.py            # User and API keys
│   │   └── sync_job.py        # Sync job tracking
│   └── utils/
│       ├── __init__.py
│       ├── database.py        # MongoDB/Redis connections
│       ├── logging.py         # Structured logging
│       └── hashing.py         # Password/content hashing
├── pyproject.toml
└── README.md
```

## Usage in Services

Each service imports the common library:

```python
# services/api-gateway/app/main.py
from common.config import get_settings
from common.models.user import User
from common.utils.logging import setup_logging, get_logger
from common.utils.database import get_mongo_database

settings = get_settings()
logger = get_logger(__name__)

@app.get("/users/{user_id}")
async def get_user(user_id: str):
    db = get_mongo_database()
    user_doc = await db.users.find_one({"_id": ObjectId(user_id)})
    return User.from_mongo(user_doc)
```

## Development

```bash
# Install with dev dependencies
pip install -e ".[dev]"

# Run tests
pytest tests/

# Type check
mypy common/

# Lint
ruff check common/
```
