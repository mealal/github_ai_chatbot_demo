# AI Search Kubernetes Deployment

This directory contains Kubernetes manifests for deploying the AI Search application.

## Directory Structure

```
k8s/
├── base/                          # Base configurations
│   ├── namespace.yaml             # Namespace definition
│   ├── configmaps/                # ConfigMaps
│   │   └── common-config.yaml     # Shared configuration
│   ├── secrets/                   # Secrets (use External Secrets in prod)
│   │   └── secrets.yaml           # Secret template
│   ├── services/                  # Service deployments
│   │   ├── api-gateway.yaml
│   │   ├── github-sync-service.yaml
│   │   ├── code-processor-service.yaml
│   │   ├── embedding-service.yaml
│   │   ├── search-service.yaml
│   │   ├── chat-service.yaml
│   │   ├── mcp-server.yaml
│   │   ├── web-ui.yaml
│   │   └── redis.yaml
│   ├── ingress.yaml               # Ingress configuration
│   ├── network-policies.yaml      # Network security policies
│   ├── monitoring/                # Observability
│   │   └── servicemonitor.yaml    # Prometheus ServiceMonitor
│   └── kustomization.yaml         # Base kustomization
├── overlays/
│   ├── staging/                   # Staging environment
│   │   ├── kustomization.yaml
│   │   └── ingress-patch.yaml
│   └── production/                # Production environment
│       ├── kustomization.yaml
│       └── ingress-patch.yaml
└── README.md
```

## Prerequisites

- Kubernetes cluster (1.25+)
- kubectl configured
- kustomize (or kubectl with kustomize support)
- NGINX Ingress Controller
- cert-manager (for TLS)
- Prometheus Operator (for monitoring)
- (Optional) NVIDIA GPU with drivers for GPU-accelerated LLM

## Deployment

### Deploy to Staging

```bash
# Preview changes
kubectl kustomize k8s/overlays/staging

# Apply
kubectl apply -k k8s/overlays/staging
```

### Deploy to Production

```bash
# Preview changes
kubectl kustomize k8s/overlays/production

# Apply
kubectl apply -k k8s/overlays/production
```

### Deploy Base (Development)

```bash
kubectl apply -k k8s/base
```

## GPU Ollama Setup (Docker Desktop)

Docker Desktop Kubernetes doesn't support NVIDIA GPU passthrough via the device plugin.
To use GPU-accelerated LLM inference, run Ollama as a standalone Docker container outside Kubernetes.

### Quick Setup

```bash
# From project root, run:
make gpu-ollama-setup
```

This will:
1. Create a GPU-enabled Ollama container on port 11435
2. Pull the `qwen2.5-coder:7b` model
3. K8s services connect via `http://host.docker.internal:11435`

### Manual Setup

```bash
# Start GPU Ollama container
docker run -d --gpus all \
  --name ollama-gpu \
  -p 11435:11434 \
  -v ollama-gpu-data:/root/.ollama \
  --restart unless-stopped \
  ollama/ollama

# Pull the model
docker exec ollama-gpu ollama pull qwen2.5-coder:7b
```

### Management Commands

```bash
make gpu-ollama-status   # Check status and loaded models
make gpu-ollama-start    # Start the container
make gpu-ollama-stop     # Stop the container
make gpu-ollama-logs     # View logs
make gpu-ollama-clean    # Remove container and volume
```

### PowerShell Script (Windows)

A more feature-rich PowerShell script is available:

```powershell
# Setup GPU Ollama
.\scripts\setup-gpu-ollama.ps1 setup

# Check status
.\scripts\setup-gpu-ollama.ps1 status

# Pull a different model
.\scripts\setup-gpu-ollama.ps1 pull-model -Model "llama3.2:3b"
```

### Configuration

The K8s ConfigMap is pre-configured to use GPU Ollama:

```yaml
# k8s/base/configmaps/common-config.yaml
LLM_PROVIDER: "ollama"
OLLAMA_MODEL: "qwen2.5-coder:7b"
OLLAMA_BASE_URL: "http://host.docker.internal:11435"
```

To switch to CPU Ollama running in K8s, update `OLLAMA_BASE_URL` to `http://ollama:11434`.

## Configuration

### Secrets Management

**Important**: The `secrets/secrets.yaml` file is a template. In production, use:

1. **External Secrets Operator** (recommended)
   ```yaml
   apiVersion: external-secrets.io/v1beta1
   kind: ExternalSecret
   metadata:
     name: ai-search-secrets
   spec:
     secretStoreRef:
       name: vault-backend
       kind: ClusterSecretStore
     target:
       name: ai-search-secrets
     data:
       - secretKey: MONGODB_URI
         remoteRef:
           key: ai-search/mongodb
           property: uri
   ```

2. **Sealed Secrets**
   ```bash
   kubeseal --format=yaml < secrets.yaml > sealed-secrets.yaml
   ```

### Environment Variables

Update `configmaps/common-config.yaml` for environment-specific settings:

| Variable | Description | Default |
|----------|-------------|---------|
| `MONGODB_DATABASE` | Database name | `ai_search` |
| `LLM_PROVIDER` | LLM provider (anthropic/openai/ollama) | `ollama` |
| `OLLAMA_MODEL` | Ollama model name | `qwen2.5-coder:7b` |
| `OLLAMA_BASE_URL` | Ollama API URL | `http://host.docker.internal:11435` |
| `LOG_LEVEL` | Logging level | `INFO` |
| `VOYAGE_EMBED_MODEL` | Voyage embedding model | `voyage-code-3` |

## Scaling

### Horizontal Pod Autoscaler

All services have HPA configured. Default settings:

| Service | Min | Max | CPU Target |
|---------|-----|-----|------------|
| api-gateway | 2 | 10 | 70% |
| search-service | 2 | 10 | 60% |
| embedding-service | 2 | 6 | 70% |
| chat-service | 2 | 8 | 70% |
| github-sync | 1 | 3 | 80% |
| code-processor | 2 | 8 | 70% |
| mcp-server | 2 | 4 | 70% |

### Manual Scaling

```bash
kubectl scale deployment/api-gateway --replicas=5 -n ai-search
```

## Network Policies

Network policies are configured to:
- Deny all traffic by default
- Allow DNS resolution
- Allow only necessary inter-service communication
- Allow external HTTPS for MongoDB Atlas and external APIs
- Allow ingress traffic only from NGINX Ingress Controller

## Monitoring

### Prometheus Metrics

Services expose metrics at `/metrics`. ServiceMonitor is configured for automatic scraping.

### Alerts

Pre-configured alerts:
- High error rate (>5%)
- Service down
- High latency (P95 > 5s)
- High memory usage (>90%)
- Frequent pod restarts
- HPA at maximum

### Grafana Dashboards

Import the following dashboards:
- Kubernetes / Views / Pods
- Kubernetes / Resources / Cluster
- Custom AI Search dashboard (create from metrics)

## Troubleshooting

### Check Pod Status

```bash
kubectl get pods -n ai-search
kubectl describe pod <pod-name> -n ai-search
kubectl logs <pod-name> -n ai-search
```

### Check Service Endpoints

```bash
kubectl get endpoints -n ai-search
```

### Test Internal Connectivity

```bash
kubectl run debug --rm -it --image=curlimages/curl -- sh
curl http://api-gateway:8000/health
```

### View HPA Status

```bash
kubectl get hpa -n ai-search
```

## Security Considerations

1. **Secrets**: Never commit real secrets. Use External Secrets Operator.
2. **Network Policies**: All services have restricted network access.
3. **Security Contexts**: All pods run as non-root with read-only filesystem.
4. **Pod Security**: Privilege escalation is disabled.
5. **TLS**: All external traffic is encrypted via cert-manager.

## Updating

### Rolling Update

```bash
# Update image tag
kubectl set image deployment/api-gateway api-gateway=ai-search/api-gateway:v1.1.0 -n ai-search
```

### Using Kustomize

Update the `images` section in the overlay's `kustomization.yaml`:

```yaml
images:
  - name: ai-search/api-gateway
    newTag: v1.1.0
```

Then apply:
```bash
kubectl apply -k k8s/overlays/production
```

## Rollback

```bash
kubectl rollout undo deployment/api-gateway -n ai-search
kubectl rollout status deployment/api-gateway -n ai-search
```
