# AI Search Deployment Guide

This guide covers deploying AI Search in various environments, from local development to production cloud deployments.

## Architecture Overview

AI Search consists of the following microservices:

| Service | Port | Description |
|---------|------|-------------|
| **api-gateway** | 8000 | REST API entry point, authentication, routing |
| **github-sync-service** | 8001 | Repository discovery and synchronization |
| **code-processor-service** | 8002 | Code parsing and chunking |
| **embedding-service** | 8003 | Vector embeddings via Voyage AI |
| **search-service** | 8004 | Semantic code search |
| **chat-service** | 8005 | LLM-powered conversational interface |
| **mcp-server** | 8006 | Model Context Protocol server |
| **web-ui** | 3000/80 | React frontend |

### External Dependencies

- **MongoDB Atlas**: Document storage and vector search
- **Redis**: Caching and message queuing
- **Voyage AI**: Code embeddings (`voyage-code-3`)
- **LLM Provider**: Anthropic Claude, OpenAI, or Ollama

## Table of Contents

1. [Local Development (Docker Compose)](#1-local-development-docker-compose)
2. [Docker Desktop Kubernetes](#2-docker-desktop-kubernetes)
3. [Cloud Deployment - AWS EKS](#3-cloud-deployment---aws-eks)
4. [Cloud Deployment - Google GKE](#4-cloud-deployment---google-gke)
5. [Cloud Deployment - Azure AKS](#5-cloud-deployment---azure-aks)
6. [LLM Configuration Options](#6-llm-configuration-options)
7. [Secrets Management](#7-secrets-management)
8. [Monitoring and Observability](#8-monitoring-and-observability)

---

## 1. Local Development (Docker Compose)

Best for: Rapid development and testing with all services running locally.

### Prerequisites

- Docker Desktop 4.x+
- Docker Compose v2+
- 16GB RAM minimum (recommended)
- MongoDB Atlas account (or local MongoDB)

### Setup

1. **Clone and configure environment**:
   ```bash
   git clone <repository>
   cd ai-search
   cp .env.example .env
   ```

2. **Edit `.env` with your credentials**:
   ```bash
   MONGODB_URI=mongodb+srv://user:pass@cluster.mongodb.net
   GITHUB_TOKEN=github_pat_xxx
   VOYAGE_API_KEY=pa-xxx
   ANTHROPIC_API_KEY=sk-ant-xxx  # Or OPENAI_API_KEY
   JWT_SECRET_KEY=your-secure-secret
   ```

3. **Start all services**:
   ```bash
   make build
   make up
   ```

4. **Verify deployment**:
   ```bash
   make health
   ```

5. **Access the application**:
   - Web UI: http://localhost:3000
   - API: http://localhost:8000
   - API Docs: http://localhost:8000/docs

### Useful Commands

```bash
make logs              # View all logs
make logs-api-gateway  # View specific service logs
make down              # Stop all services
make clean             # Remove containers and volumes
make restart-chat-service  # Restart specific service
```

### Development Mode with Hot Reload

```bash
make dev
```

This mounts source code as volumes for live reloading.

---

## 2. Docker Desktop Kubernetes

Best for: Testing Kubernetes manifests locally before cloud deployment.

### Prerequisites

- Docker Desktop with Kubernetes enabled
- kubectl configured
- 16GB RAM allocated to Docker Desktop

### Quick Start

```bash
# Build images
docker build -t ai-search/api-gateway:latest -f services/api-gateway/Dockerfile .
docker build -t ai-search/github-sync-service:latest -f services/github-sync-service/Dockerfile .
docker build -t ai-search/code-processor-service:latest -f services/code-processor-service/Dockerfile .
docker build -t ai-search/embedding-service:latest -f services/embedding-service/Dockerfile .
docker build -t ai-search/search-service:latest -f services/search-service/Dockerfile .
docker build -t ai-search/chat-service:latest -f services/chat-service/Dockerfile .
docker build -t ai-search/mcp-server:latest -f services/mcp-server/Dockerfile .
docker build -t ai-search/web-ui:latest -f web-ui/Dockerfile web-ui/

# Load images into Kind (if using Kind cluster)
kind load docker-image ai-search/api-gateway:latest --name desktop
# ... repeat for other images

# Deploy
kubectl apply -k k8s/base

# Verify
kubectl get pods -n ai-search
```

### Configure Secrets

Edit `k8s/base/secrets/secrets.yaml` with your actual credentials before deploying:

```yaml
stringData:
  MONGODB_URI: "mongodb+srv://user:pass@cluster.mongodb.net"
  GITHUB_TOKEN: "github_pat_xxx"
  VOYAGE_API_KEY: "pa-xxx"
  LLM_ANTHROPIC_API_KEY: "sk-ant-xxx"
  JWT_SECRET_KEY: "your-secure-secret"
```

### Access Services

```bash
# Port-forward API Gateway
kubectl port-forward -n ai-search svc/api-gateway 8080:8080

# Port-forward Web UI
kubectl port-forward -n ai-search svc/web-ui 3000:80
```

Or use the LoadBalancer service (Docker Desktop provides localhost LoadBalancer):
- API: http://localhost:8080
- Web UI: http://localhost:80

### GPU Ollama Setup (Docker Desktop)

Docker Desktop Kubernetes doesn't support NVIDIA GPU passthrough. Run Ollama separately:

```bash
# Setup GPU Ollama container
make gpu-ollama-setup

# Or manually:
docker run -d --gpus all \
  --name ollama-gpu \
  -p 11435:11434 \
  -v ollama-gpu-data:/root/.ollama \
  --restart unless-stopped \
  ollama/ollama

docker exec ollama-gpu ollama pull qwen2.5-coder:7b
```

K8s services connect via `http://host.docker.internal:11435`.

See [LLM Configuration Options](#6-llm-configuration-options) for details.

---

## 3. Cloud Deployment - AWS EKS

Best for: Production deployments on AWS.

### Prerequisites

- AWS CLI configured
- eksctl installed
- kubectl configured
- ECR repository for images

### Create EKS Cluster

```bash
eksctl create cluster \
  --name ai-search-prod \
  --region us-west-2 \
  --nodegroup-name workers \
  --node-type m5.xlarge \
  --nodes 3 \
  --nodes-min 2 \
  --nodes-max 10 \
  --managed

# Update kubeconfig
aws eks update-kubeconfig --name ai-search-prod --region us-west-2
```

### Push Images to ECR

```bash
# Create ECR repositories
aws ecr create-repository --repository-name ai-search/api-gateway
# ... repeat for other services

# Login to ECR
aws ecr get-login-password --region us-west-2 | \
  docker login --username AWS --password-stdin <account>.dkr.ecr.us-west-2.amazonaws.com

# Tag and push
docker tag ai-search/api-gateway:latest <account>.dkr.ecr.us-west-2.amazonaws.com/ai-search/api-gateway:v1.0.0
docker push <account>.dkr.ecr.us-west-2.amazonaws.com/ai-search/api-gateway:v1.0.0
```

### Install Dependencies

```bash
# NGINX Ingress Controller
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.9.4/deploy/static/provider/aws/deploy.yaml

# External Secrets Operator (recommended)
helm repo add external-secrets https://charts.external-secrets.io
helm install external-secrets external-secrets/external-secrets -n external-secrets --create-namespace
```

### Configure Secrets with AWS Secrets Manager

1. Create secrets in AWS Secrets Manager:
   ```bash
   aws secretsmanager create-secret \
     --name ai-search/production \
     --secret-string '{"MONGODB_URI":"...", "GITHUB_TOKEN":"...", ...}'
   ```

2. Create ExternalSecret:
   ```yaml
   apiVersion: external-secrets.io/v1beta1
   kind: ExternalSecret
   metadata:
     name: ai-search-secrets
     namespace: ai-search
   spec:
     refreshInterval: 1h
     secretStoreRef:
       kind: ClusterSecretStore
       name: aws-secrets-manager
     target:
       name: ai-search-secrets
     dataFrom:
       - extract:
           key: ai-search/production
   ```

### Deploy to Production

```bash
# Update image references in kustomization
# k8s/overlays/production/kustomization.yaml

kubectl apply -k k8s/overlays/production
```

### Configure ALB Ingress (Alternative)

For AWS Application Load Balancer:

```bash
# Install AWS Load Balancer Controller
helm repo add eks https://aws.github.io/eks-charts
helm install aws-load-balancer-controller eks/aws-load-balancer-controller \
  -n kube-system \
  --set clusterName=ai-search-prod
```

Update ingress with ALB annotations:
```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  annotations:
    kubernetes.io/ingress.class: alb
    alb.ingress.kubernetes.io/scheme: internet-facing
    alb.ingress.kubernetes.io/target-type: ip
```

---

## 4. Cloud Deployment - Google GKE

Best for: Production deployments on Google Cloud.

### Create GKE Cluster

```bash
gcloud container clusters create ai-search-prod \
  --zone us-central1-a \
  --num-nodes 3 \
  --machine-type e2-standard-4 \
  --enable-autoscaling \
  --min-nodes 2 \
  --max-nodes 10

# Get credentials
gcloud container clusters get-credentials ai-search-prod --zone us-central1-a
```

### Push Images to GCR/Artifact Registry

```bash
# Configure Docker for GCR
gcloud auth configure-docker

# Tag and push
docker tag ai-search/api-gateway:latest gcr.io/<project>/ai-search/api-gateway:v1.0.0
docker push gcr.io/<project>/ai-search/api-gateway:v1.0.0
```

### Configure Secrets with Secret Manager

```bash
# Create secret
echo -n "mongodb+srv://..." | gcloud secrets create mongodb-uri --data-file=-

# Grant access to GKE service account
gcloud secrets add-iam-policy-binding mongodb-uri \
  --member=serviceAccount:<project>.svc.id.goog[ai-search/default] \
  --role=roles/secretmanager.secretAccessor
```

Use Workload Identity and External Secrets Operator to sync secrets.

### Deploy

```bash
kubectl apply -k k8s/overlays/production
```

### Configure Cloud Load Balancer

GKE automatically provisions Cloud Load Balancer for LoadBalancer services. For advanced routing, use GKE Ingress:

```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  annotations:
    kubernetes.io/ingress.class: gce
    kubernetes.io/ingress.global-static-ip-name: ai-search-ip
spec:
  # ... routes
```

---

## 5. Cloud Deployment - Azure AKS

Best for: Production deployments on Azure.

### Create AKS Cluster

```bash
# Create resource group
az group create --name ai-search-rg --location eastus

# Create AKS cluster
az aks create \
  --resource-group ai-search-rg \
  --name ai-search-prod \
  --node-count 3 \
  --node-vm-size Standard_D4s_v3 \
  --enable-cluster-autoscaler \
  --min-count 2 \
  --max-count 10 \
  --generate-ssh-keys

# Get credentials
az aks get-credentials --resource-group ai-search-rg --name ai-search-prod
```

### Push Images to ACR

```bash
# Create ACR
az acr create --resource-group ai-search-rg --name aisearchacr --sku Basic

# Login
az acr login --name aisearchacr

# Tag and push
docker tag ai-search/api-gateway:latest aisearchacr.azurecr.io/ai-search/api-gateway:v1.0.0
docker push aisearchacr.azurecr.io/ai-search/api-gateway:v1.0.0

# Attach ACR to AKS
az aks update --resource-group ai-search-rg --name ai-search-prod --attach-acr aisearchacr
```

### Configure Secrets with Key Vault

```bash
# Create Key Vault
az keyvault create --name ai-search-kv --resource-group ai-search-rg

# Add secrets
az keyvault secret set --vault-name ai-search-kv --name mongodb-uri --value "mongodb+srv://..."
```

Use Azure Key Vault Provider for Secrets Store CSI Driver:

```bash
az aks enable-addons --addons azure-keyvault-secrets-provider --name ai-search-prod --resource-group ai-search-rg
```

### Deploy

```bash
kubectl apply -k k8s/overlays/production
```

---

## 6. LLM Configuration Options

AI Search supports multiple LLM providers for the chat service.

### Option A: Anthropic Claude (Recommended for Production)

```yaml
# ConfigMap
LLM_PROVIDER: "anthropic"
ANTHROPIC_MODEL: "claude-sonnet-4-20250514"

# Secret
LLM_ANTHROPIC_API_KEY: "sk-ant-xxx"
```

### Option B: OpenAI

```yaml
# ConfigMap
LLM_PROVIDER: "openai"
OPENAI_MODEL: "gpt-4-turbo"

# Secret
LLM_OPENAI_API_KEY: "sk-xxx"
```

### Option C: Ollama (Self-Hosted)

#### CPU Ollama in Kubernetes

Deploy Ollama as a Kubernetes pod:

```bash
kubectl apply -f k8s/ollama.yaml
```

Configure services:
```yaml
# ConfigMap
LLM_PROVIDER: "ollama"
OLLAMA_MODEL: "qwen2.5-coder:7b"
OLLAMA_BASE_URL: "http://ollama:11434"
```

#### GPU Ollama (Docker Desktop)

Docker Desktop K8s doesn't support GPU passthrough. Run Ollama separately:

```bash
make gpu-ollama-setup
```

Configure services:
```yaml
# ConfigMap
LLM_PROVIDER: "ollama"
OLLAMA_MODEL: "qwen2.5-coder:7b"
OLLAMA_BASE_URL: "http://host.docker.internal:11435"
```

#### GPU Ollama (Cloud with GPU Nodes)

For cloud deployments with GPU nodes:

```bash
# Install NVIDIA device plugin
kubectl apply -f k8s/nvidia-device-plugin.yaml

# Deploy GPU-enabled Ollama
kubectl apply -f k8s/ollama.yaml  # Ensure GPU resources are requested
```

```yaml
# ConfigMap
LLM_PROVIDER: "ollama"
OLLAMA_MODEL: "qwen2.5-coder:7b"
OLLAMA_BASE_URL: "http://ollama:11434"
```

### Switching LLM Providers

1. Update ConfigMap:
   ```bash
   kubectl edit configmap common-config -n ai-search
   ```

2. Restart chat-service:
   ```bash
   kubectl rollout restart deployment/chat-service -n ai-search
   ```

---

## 7. Secrets Management

### Development (Not Recommended for Production)

Direct secrets in `k8s/base/secrets/secrets.yaml`:
```yaml
stringData:
  MONGODB_URI: "mongodb+srv://..."
```

### Production Options

#### External Secrets Operator

```yaml
apiVersion: external-secrets.io/v1beta1
kind: ExternalSecret
metadata:
  name: ai-search-secrets
spec:
  refreshInterval: 1h
  secretStoreRef:
    kind: ClusterSecretStore
    name: vault-backend  # or aws-secrets-manager, gcp-secret-manager, azure-keyvault
  target:
    name: ai-search-secrets
  dataFrom:
    - extract:
        key: ai-search/secrets
```

#### Sealed Secrets

```bash
# Install Sealed Secrets controller
helm repo add sealed-secrets https://bitnami-labs.github.io/sealed-secrets
helm install sealed-secrets sealed-secrets/sealed-secrets -n kube-system

# Seal your secret
kubeseal --format yaml < secret.yaml > sealed-secret.yaml
kubectl apply -f sealed-secret.yaml
```

#### HashiCorp Vault

```bash
# Install Vault Agent Injector
helm repo add hashicorp https://helm.releases.hashicorp.com
helm install vault hashicorp/vault --set "injector.enabled=true"
```

Add annotations to pods:
```yaml
annotations:
  vault.hashicorp.com/agent-inject: "true"
  vault.hashicorp.com/role: "ai-search"
  vault.hashicorp.com/agent-inject-secret-config: "secret/ai-search"
```

---

## 8. Monitoring and Observability

### Prometheus + Grafana

```bash
# Install Prometheus stack
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm install prometheus prometheus-community/kube-prometheus-stack -n monitoring --create-namespace
```

ServiceMonitor is already configured in `k8s/base/monitoring/servicemonitor.yaml`.

### Logging

All services output structured JSON logs. Configure log aggregation:

```bash
# Install Loki stack
helm repo add grafana https://grafana.github.io/helm-charts
helm install loki grafana/loki-stack -n monitoring
```

### Health Checks

All services expose:
- `GET /health` - Liveness probe
- `GET /health/ready` - Readiness probe

### Metrics Endpoints

All services expose Prometheus metrics at `/metrics`.

---

## Environment-Specific Deployments

### Staging

```bash
kubectl apply -k k8s/overlays/staging
```

Features:
- Single replica per service
- Reduced resource requests
- Debug logging enabled
- Namespace: `ai-search-staging`

### Production

```bash
kubectl apply -k k8s/overlays/production
```

Features:
- Multiple replicas with HPA
- Production-grade resource limits
- Info logging
- Namespace: `ai-search-production`

---

## Troubleshooting

### Check Pod Status

```bash
kubectl get pods -n ai-search
kubectl describe pod <pod-name> -n ai-search
kubectl logs <pod-name> -n ai-search
```

### Check Service Connectivity

```bash
kubectl exec -it <pod-name> -n ai-search -- curl http://api-gateway:8000/health
```

### MongoDB Connection Issues

Ensure MongoDB Atlas allows connections from your cluster's IP range or use VPC peering.

### Image Pull Errors

```bash
kubectl describe pod <pod-name> -n ai-search | grep -A5 "Events"
```

Verify image exists and imagePullSecrets are configured.

### Rollback Deployment

```bash
kubectl rollout undo deployment/api-gateway -n ai-search
kubectl rollout status deployment/api-gateway -n ai-search
```
