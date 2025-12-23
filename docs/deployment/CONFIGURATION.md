# AI Search Configuration Reference

Complete reference for all configuration options.

## Environment Variables

### MongoDB

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `MONGODB_URI` | MongoDB connection string | - | Yes |
| `MONGODB_DATABASE` | Database name | `ai_search` | No |

### Redis

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `REDIS_URL` | Redis connection URL | `redis://redis:6379/0` | Yes |
| `REDIS_PASSWORD` | Redis password | - | No |

### GitHub

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `GITHUB_TOKEN` | GitHub Personal Access Token | - | Yes |
| `GITHUB_ORG_NAME` | Organization to discover repos from | `epicgames` | No |
| `GITHUB_API_BASE_URL` | GitHub API base URL | `https://api.github.com` | No |
| `GITHUB_RATE_LIMIT_BUFFER` | Buffer before hitting rate limit | `100` | No |

**GitHub Enterprise**: To use GitHub Enterprise instead of github.com, set:
```bash
GITHUB_API_BASE_URL=https://github.mycompany.com/api/v3
```

### Voyage AI (Embeddings)

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `VOYAGE_API_KEY` | Voyage AI API key | - | Yes |
| `VOYAGE_EMBED_MODEL` | Embedding model | `voyage-code-3` | No |
| `VOYAGE_RERANK_MODEL` | Reranking model | `rerank-2` | No |

### LLM Configuration

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `LLM_PROVIDER` | LLM provider (`anthropic`, `openai`, `ollama`) | `ollama` | No |

#### Anthropic (when LLM_PROVIDER=anthropic)

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `LLM_ANTHROPIC_API_KEY` | Anthropic API key | - | Yes* |
| `ANTHROPIC_MODEL` | Model name | `claude-sonnet-4-20250514` | No |

#### OpenAI (when LLM_PROVIDER=openai)

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `LLM_OPENAI_API_KEY` | OpenAI API key | - | Yes* |
| `OPENAI_MODEL` | Model name | `gpt-4-turbo` | No |

#### Ollama (when LLM_PROVIDER=ollama)

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `OLLAMA_BASE_URL` | Ollama API URL | `http://ollama:11434` | No |
| `OLLAMA_MODEL` | Model name | `qwen2.5-coder:7b` | No |

### JWT Authentication

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `JWT_SECRET_KEY` | Secret key for signing JWTs | - | Yes |
| `JWT_ALGORITHM` | JWT algorithm | `HS256` | No |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | Access token expiry | `15` | No |
| `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | Refresh token expiry | `7` | No |

### Service URLs (Internal)

| Variable | Description | Default |
|----------|-------------|---------|
| `API_GATEWAY_URL` | API Gateway internal URL | `http://api-gateway:8000` |
| `GITHUB_SYNC_URL` | GitHub Sync service URL | `http://github-sync-service:8001` |
| `CODE_PROCESSOR_URL` | Code Processor service URL | `http://code-processor-service:8002` |
| `EMBEDDING_URL` | Embedding service URL | `http://embedding-service:8003` |
| `SEARCH_URL` | Search service URL | `http://search-service:8004` |
| `CHAT_URL` | Chat service URL | `http://chat-service:8005` |
| `MCP_SERVER_URL` | MCP server URL | `http://mcp-server:8006` |

### Logging

| Variable | Description | Default | Options |
|----------|-------------|---------|---------|
| `LOG_LEVEL` | Logging level | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `LOG_FORMAT` | Log format | `json` | `json`, `text` |

---

## Kubernetes Configuration Files

### ConfigMap: common-config

Location: `k8s/base/configmaps/common-config.yaml`

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: common-config
  namespace: ai-search
data:
  MONGODB_DATABASE: "ai_search"
  REDIS_PORT: "6379"
  REDIS_DB: "0"

  # Service URLs
  API_GATEWAY_URL: "http://api-gateway:8000"
  GITHUB_SYNC_URL: "http://github-sync-service:8001"
  CODE_PROCESSOR_URL: "http://code-processor-service:8002"
  EMBEDDING_URL: "http://embedding-service:8003"
  SEARCH_URL: "http://search-service:8004"
  CHAT_URL: "http://chat-service:8005"
  MCP_SERVER_URL: "http://mcp-server:8006"

  # Voyage AI
  VOYAGE_EMBED_MODEL: "voyage-code-3"
  VOYAGE_RERANK_MODEL: "rerank-2"

  # LLM (choose one provider)
  LLM_PROVIDER: "ollama"
  ANTHROPIC_MODEL: "claude-sonnet-4-20250514"
  OPENAI_MODEL: "gpt-4-turbo"
  OLLAMA_MODEL: "qwen2.5-coder:7b"
  OLLAMA_BASE_URL: "http://host.docker.internal:11435"  # GPU Ollama outside K8s
  # OLLAMA_BASE_URL: "http://ollama:11434"  # CPU Ollama in K8s

  # JWT
  JWT_ALGORITHM: "HS256"
  JWT_ACCESS_TOKEN_EXPIRE_MINUTES: "15"
  JWT_REFRESH_TOKEN_EXPIRE_DAYS: "7"

  # Logging
  LOG_LEVEL: "INFO"
  LOG_FORMAT: "json"
```

### Secret: ai-search-secrets

Location: `k8s/base/secrets/secrets.yaml`

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: ai-search-secrets
  namespace: ai-search
type: Opaque
stringData:
  MONGODB_URI: "mongodb+srv://user:pass@cluster.mongodb.net"
  REDIS_URL: "redis://redis:6379/0"
  GITHUB_TOKEN: "github_pat_xxx"
  VOYAGE_API_KEY: "pa-xxx"
  LLM_ANTHROPIC_API_KEY: "sk-ant-xxx"
  LLM_OPENAI_API_KEY: ""
  JWT_SECRET_KEY: "your-secure-secret-key"
```

---

## LLM Provider Configurations

### Configuration A: Anthropic Claude (Recommended)

```yaml
# ConfigMap
LLM_PROVIDER: "anthropic"
ANTHROPIC_MODEL: "claude-sonnet-4-20250514"

# Secret
LLM_ANTHROPIC_API_KEY: "sk-ant-api03-xxx"
```

### Configuration B: OpenAI GPT-4

```yaml
# ConfigMap
LLM_PROVIDER: "openai"
OPENAI_MODEL: "gpt-4-turbo"

# Secret
LLM_OPENAI_API_KEY: "sk-xxx"
```

### Configuration C: Ollama (CPU in Kubernetes)

```yaml
# ConfigMap
LLM_PROVIDER: "ollama"
OLLAMA_MODEL: "qwen2.5-coder:7b"
OLLAMA_BASE_URL: "http://ollama:11434"
```

Deploy Ollama pod:
```bash
kubectl apply -f k8s/ollama.yaml
```

### Configuration D: Ollama (GPU outside Kubernetes)

For Docker Desktop where GPU passthrough isn't available in K8s:

```yaml
# ConfigMap
LLM_PROVIDER: "ollama"
OLLAMA_MODEL: "qwen2.5-coder:7b"
OLLAMA_BASE_URL: "http://host.docker.internal:11435"
```

Setup GPU Ollama:
```bash
make gpu-ollama-setup
```

### Configuration E: Ollama (GPU in Cloud Kubernetes)

For cloud K8s with GPU nodes:

```yaml
# ConfigMap
LLM_PROVIDER: "ollama"
OLLAMA_MODEL: "qwen2.5-coder:7b"
OLLAMA_BASE_URL: "http://ollama:11434"
```

Deploy with GPU resources:
```bash
kubectl apply -f k8s/nvidia-device-plugin.yaml
kubectl apply -f k8s/ollama.yaml  # Must have GPU resource requests
```

---

## Environment-Specific Overrides

### Staging

Location: `k8s/overlays/staging/kustomization.yaml`

- Namespace: `ai-search-staging`
- Replicas: 1 per service
- Resources: Reduced (100m CPU, 256Mi memory)
- HPA: min 1, max 3
- Log level: DEBUG

### Production

Location: `k8s/overlays/production/kustomization.yaml`

- Namespace: `ai-search-production`
- Replicas: 2-3 per service
- Resources: Production-grade (500m-1000m CPU, 1-2Gi memory)
- HPA: min 2-3, max 10-15
- Log level: INFO
- Image tags: Versioned (v1.0.0)

---

## Resource Requirements

### Minimum (Development)

| Service | CPU Request | Memory Request |
|---------|-------------|----------------|
| api-gateway | 100m | 256Mi |
| github-sync-service | 100m | 256Mi |
| code-processor-service | 100m | 256Mi |
| embedding-service | 100m | 256Mi |
| search-service | 100m | 256Mi |
| chat-service | 100m | 256Mi |
| mcp-server | 100m | 256Mi |
| web-ui | 50m | 128Mi |
| redis | 100m | 256Mi |

**Total**: ~1 CPU, ~2.5GB RAM

### Recommended (Production)

| Service | CPU Request | Memory Request | CPU Limit | Memory Limit |
|---------|-------------|----------------|-----------|--------------|
| api-gateway | 500m | 1Gi | 2000m | 2Gi |
| github-sync-service | 1000m | 2Gi | 4000m | 8Gi |
| code-processor-service | 1000m | 2Gi | 4000m | 4Gi |
| embedding-service | 500m | 1Gi | 2000m | 2Gi |
| search-service | 1000m | 2Gi | 4000m | 4Gi |
| chat-service | 500m | 1Gi | 2000m | 2Gi |
| mcp-server | 250m | 512Mi | 1000m | 1Gi |
| web-ui | 100m | 256Mi | 500m | 512Mi |

---

## Network Configuration

### Service Ports

| Service | Container Port | Service Port | Protocol |
|---------|---------------|--------------|----------|
| api-gateway | 8000 | 8080 | HTTP |
| github-sync-service | 8001 | 8001 | HTTP |
| code-processor-service | 8002 | 8002 | HTTP |
| embedding-service | 8003 | 8003 | HTTP |
| search-service | 8004 | 8004 | HTTP |
| chat-service | 8005 | 8005 | HTTP |
| mcp-server | 8006 | 8006 | HTTP |
| web-ui | 80 | 80 | HTTP |
| redis | 6379 | 6379 | TCP |
| ollama | 11434 | 11434 | HTTP |

### Ingress Routes

Default ingress configuration:

```yaml
/api/* -> api-gateway:8080
/      -> web-ui:80
```

---

## Security Configuration

### Pod Security Context

All pods run with:
```yaml
securityContext:
  runAsNonRoot: true
  runAsUser: 1000
  readOnlyRootFilesystem: true
  allowPrivilegeEscalation: false
```

### Network Policies

See `k8s/base/network-policies.yaml` for inter-service communication rules.

### Secrets Rotation

For production, use:
- External Secrets Operator with cloud secret managers
- Sealed Secrets for GitOps
- HashiCorp Vault for dynamic secrets
