# AI Search Quick Start Guide

Get AI Search running in under 10 minutes.

## Choose Your Deployment

| Scenario | Best For | Guide |
|----------|----------|-------|
| [Docker Compose](#docker-compose-local) | Local development | Fastest setup |
| [Docker Desktop K8s](#docker-desktop-kubernetes) | Testing K8s manifests | Pre-production testing |
| [Cloud K8s](#cloud-kubernetes) | Production | AWS/GCP/Azure |

---

## Docker Compose (Local)

### Prerequisites
- Docker Desktop 4.x+
- MongoDB Atlas account

### Steps

```bash
# 1. Clone repository
git clone <repository>
cd ai-search

# 2. Create environment file
cat > .env << 'EOF'
MONGODB_URI=mongodb+srv://user:pass@cluster.mongodb.net
GITHUB_TOKEN=github_pat_xxx
VOYAGE_API_KEY=pa-xxx
ANTHROPIC_API_KEY=sk-ant-xxx
JWT_SECRET_KEY=$(openssl rand -base64 32)
EOF

# 3. Start services
make build && make up

# 4. Verify
make health
```

### Access
- Web UI: http://localhost:3000
- API: http://localhost:8000/docs

---

## Docker Desktop Kubernetes

### Prerequisites
- Docker Desktop with Kubernetes enabled
- kubectl

### Steps

```bash
# 1. Build all images
docker build -t ai-search/api-gateway:latest -f services/api-gateway/Dockerfile .
docker build -t ai-search/github-sync-service:latest -f services/github-sync-service/Dockerfile .
docker build -t ai-search/code-processor-service:latest -f services/code-processor-service/Dockerfile .
docker build -t ai-search/embedding-service:latest -f services/embedding-service/Dockerfile .
docker build -t ai-search/search-service:latest -f services/search-service/Dockerfile .
docker build -t ai-search/chat-service:latest -f services/chat-service/Dockerfile .
docker build -t ai-search/mcp-server:latest -f services/mcp-server/Dockerfile .
docker build -t ai-search/web-ui:latest -f web-ui/Dockerfile web-ui/

# 2. Edit secrets (IMPORTANT!)
# Edit k8s/base/secrets/secrets.yaml with your credentials

# 3. Deploy
kubectl apply -k k8s/base

# 4. Wait for pods
kubectl get pods -n ai-search -w

# 5. Port-forward
kubectl port-forward -n ai-search svc/api-gateway 8080:8080 &
kubectl port-forward -n ai-search svc/web-ui 3000:80 &
```

### Access
- Web UI: http://localhost:3000
- API: http://localhost:8080/docs

### GPU Ollama (Optional)

For local LLM with GPU acceleration:

```bash
make gpu-ollama-setup
```

This runs Ollama outside K8s (Docker Desktop doesn't support GPU passthrough in K8s).
Services connect via `http://host.docker.internal:11435`.

---

## Cloud Kubernetes

### AWS EKS

```bash
# 1. Create cluster
eksctl create cluster --name ai-search --region us-west-2 --nodes 3

# 2. Push images to ECR
aws ecr get-login-password | docker login --username AWS --password-stdin <account>.dkr.ecr.us-west-2.amazonaws.com
docker tag ai-search/api-gateway:latest <account>.dkr.ecr.us-west-2.amazonaws.com/ai-search/api-gateway:v1.0.0
docker push <account>.dkr.ecr.us-west-2.amazonaws.com/ai-search/api-gateway:v1.0.0
# ... repeat for other services

# 3. Update image references in k8s/overlays/production/kustomization.yaml

# 4. Configure secrets (use AWS Secrets Manager)

# 5. Deploy
kubectl apply -k k8s/overlays/production
```

### Google GKE

```bash
# 1. Create cluster
gcloud container clusters create ai-search --zone us-central1-a --num-nodes 3

# 2. Push images to GCR
gcloud auth configure-docker
docker tag ai-search/api-gateway:latest gcr.io/<project>/ai-search/api-gateway:v1.0.0
docker push gcr.io/<project>/ai-search/api-gateway:v1.0.0
# ... repeat for other services

# 3. Update image references in k8s/overlays/production/kustomization.yaml

# 4. Configure secrets (use Secret Manager)

# 5. Deploy
kubectl apply -k k8s/overlays/production
```

### Azure AKS

```bash
# 1. Create cluster
az group create --name ai-search-rg --location eastus
az aks create --resource-group ai-search-rg --name ai-search --node-count 3

# 2. Push images to ACR
az acr create --resource-group ai-search-rg --name aisearchacr --sku Basic
az acr login --name aisearchacr
docker tag ai-search/api-gateway:latest aisearchacr.azurecr.io/ai-search/api-gateway:v1.0.0
docker push aisearchacr.azurecr.io/ai-search/api-gateway:v1.0.0
# ... repeat for other services

# 3. Attach ACR to AKS
az aks update --resource-group ai-search-rg --name ai-search --attach-acr aisearchacr

# 4. Configure secrets (use Key Vault)

# 5. Deploy
kubectl apply -k k8s/overlays/production
```

---

## Configuration Quick Reference

### Required Secrets

| Secret | Description | Where to Get |
|--------|-------------|--------------|
| `MONGODB_URI` | MongoDB connection string | MongoDB Atlas |
| `GITHUB_TOKEN` | GitHub PAT (read:repo scope) | GitHub Settings > Developer |
| `VOYAGE_API_KEY` | Voyage AI API key | voyageai.com |
| `JWT_SECRET_KEY` | JWT signing key | `openssl rand -base64 32` |

### LLM Provider (Choose One)

| Provider | Required Secret | Config |
|----------|-----------------|--------|
| Anthropic | `LLM_ANTHROPIC_API_KEY` | `LLM_PROVIDER=anthropic` |
| OpenAI | `LLM_OPENAI_API_KEY` | `LLM_PROVIDER=openai` |
| Ollama | None | `LLM_PROVIDER=ollama` |

### Ollama Options

| Deployment | OLLAMA_BASE_URL | Notes |
|------------|-----------------|-------|
| K8s pod (CPU) | `http://ollama:11434` | Apply `k8s/ollama.yaml` |
| Docker (GPU) | `http://host.docker.internal:11435` | Run `make gpu-ollama-setup` |

---

## Verify Deployment

### Check All Services

```bash
# Docker Compose
make health

# Kubernetes
kubectl get pods -n ai-search
for svc in api-gateway search-service chat-service; do
  echo "=== $svc ==="
  kubectl exec -n ai-search deploy/$svc -- curl -s localhost:8000/health
done
```

### Test API

```bash
# Get JWT token
TOKEN=$(curl -s -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"test@test.com","password":"test123"}' | jq -r '.access_token')

# List repositories
curl -H "Authorization: Bearer $TOKEN" http://localhost:8000/repositories
```

### Test Search

```bash
curl -X POST http://localhost:8000/search \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query": "authentication handler", "limit": 5}'
```

---

## Common Issues

### Pods not starting
```bash
kubectl describe pod <pod-name> -n ai-search
kubectl logs <pod-name> -n ai-search
```

### MongoDB connection failed
- Check IP whitelist in MongoDB Atlas
- Verify connection string format

### Images not found
```bash
# Docker Desktop K8s uses local images
docker images | grep ai-search

# For Kind clusters, load images:
kind load docker-image ai-search/api-gateway:latest --name <cluster>
```

### LLM not responding
```bash
# Check Ollama status
make gpu-ollama-status

# Or check cloud LLM API key
kubectl get secret ai-search-secrets -n ai-search -o jsonpath='{.data.LLM_ANTHROPIC_API_KEY}' | base64 -d
```

---

## Next Steps

1. [Full Deployment Guide](./DEPLOYMENT.md) - Detailed configuration options
2. [Architecture Overview](../architecture/ARCHITECTURE.md) - System design
3. [API Reference](../api/README.md) - API documentation
