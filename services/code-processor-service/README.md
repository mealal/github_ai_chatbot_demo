# Code Processor Service

Parses code files and creates semantically meaningful chunks for embedding and search.

## Overview

The Code Processor Service:

- **Parses Code**: Uses language-specific parsers for syntax-aware processing
- **Creates Chunks**: Breaks code into semantic units (functions, classes, etc.)
- **Extracts Metadata**: Captures signatures, docstrings, and context
- **Stores Results**: Saves chunks to MongoDB for embedding

## Port

- **Default**: 8002

## Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/process` | POST | Process a code file |
| `/languages` | GET | List supported languages |

## Project Structure

```
code-processor-service/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI application
│   ├── parsers/
│   │   ├── __init__.py       # Parser factory
│   │   ├── base.py           # Base parser interface
│   │   ├── python_parser.py  # Python parser
│   │   ├── javascript_parser.py
│   │   └── cpp_parser.py     # C/C++ parser
│   └── chunkers/
│       ├── __init__.py
│       └── semantic_chunker.py  # Semantic chunking logic
├── tests/
├── pyproject.toml
├── Dockerfile
└── README.md
```

## Supported Languages

| Language | Extensions | Parser |
|----------|------------|--------|
| Python | `.py` | AST-based |
| JavaScript | `.js`, `.jsx` | Tree-sitter |
| TypeScript | `.ts`, `.tsx` | Tree-sitter |
| C/C++ | `.c`, `.cpp`, `.h`, `.hpp` | Tree-sitter |
| Java | `.java` | Tree-sitter |
| Go | `.go` | Tree-sitter |
| Rust | `.rs` | Tree-sitter |
| C# | `.cs` | Tree-sitter |
| Ruby | `.rb` | Tree-sitter |
| PHP | `.php` | Tree-sitter |

## Chunk Types

| Type | Description |
|------|-------------|
| `function` | Standalone functions |
| `method` | Class methods |
| `class` | Class definitions |
| `module` | Module-level code |
| `interface` | Interface definitions |
| `struct` | Struct definitions |

## Configuration

Environment variables:

| Variable | Description | Default |
|----------|-------------|---------|
| `SERVICE_HOST` | Host to bind | `0.0.0.0` |
| `SERVICE_PORT` | Port to bind | `8002` |
| `MONGODB_URI` | MongoDB connection | Required |
| `REDIS_URL` | Redis URL | Required |

## Chunking Strategy

### Semantic Chunking

1. **Parse**: Build syntax tree for the language
2. **Identify**: Find semantic boundaries (functions, classes)
3. **Extract**: Pull out each unit with context
4. **Enrich**: Add metadata (signature, docstring, imports)
5. **Store**: Save to MongoDB with file reference

### Chunk Size

- **Target**: 256-512 tokens per chunk
- **Min**: 50 tokens
- **Max**: 1024 tokens

Large functions are split at logical boundaries (blocks, loops).

## Running Locally

```bash
# Install dependencies
cd services/code-processor-service
pip install -e ".[dev]"

# Run with uvicorn
uvicorn app.main:app --reload --port 8002
```

## Docker

```bash
# Build
docker build -t ai-search/code-processor-service:latest .

# Run
docker run -p 8002:8002 --env-file .env ai-search/code-processor-service:latest
```

## API Examples

### Process File

```bash
curl -X POST http://localhost:8002/process \
  -H "Content-Type: application/json" \
  -d '{
    "file_id": "...",
    "repository_id": "...",
    "path": "src/auth.py",
    "language": "python",
    "content": "def authenticate(user, password):\n    ..."
  }'
```

Response:
```json
{
  "file_id": "...",
  "chunks_created": 3,
  "chunks": [
    {
      "chunk_id": "...",
      "chunk_type": "function",
      "name": "authenticate",
      "start_line": 1,
      "end_line": 15,
      "content_preview": "def authenticate(user, password):..."
    }
  ]
}
```

### List Languages

```bash
curl http://localhost:8002/languages
```

Response:
```json
{
  "languages": {
    "python": [".py"],
    "javascript": [".js", ".jsx"],
    "typescript": [".ts", ".tsx"],
    "cpp": [".cpp", ".hpp", ".cc", ".cxx"],
    "c": [".c", ".h"]
  }
}
```

## Adding a New Parser

1. Create parser file in `app/parsers/`:

```python
# app/parsers/kotlin_parser.py
from app.parsers.base import BaseParser, ParseResult

class KotlinParser(BaseParser):
    def parse(self, content: str) -> ParseResult:
        # Implementation
        pass
```

2. Register in `app/parsers/__init__.py`:

```python
from app.parsers.kotlin_parser import KotlinParser

PARSERS = {
    "kotlin": KotlinParser,
    # ...
}
```

3. Add to supported languages in main.py

## Testing

```bash
# Run tests
pytest tests/ -v

# Test specific parser
pytest tests/test_python_parser.py -v
```

## Metadata Extraction

For each chunk, the service extracts:

- **Signature**: Function/method signature
- **Docstring**: Documentation string
- **Imports**: Required imports
- **Dependencies**: Called functions/classes
- **Decorators**: Applied decorators (Python)
- **Visibility**: Public/private/protected
