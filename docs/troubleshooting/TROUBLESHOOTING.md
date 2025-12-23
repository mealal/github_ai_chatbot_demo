# AI Search Troubleshooting Guide

Common issues and their solutions for AI Search.

## Table of Contents

1. [Service Issues](#service-issues)
2. [Database Issues](#database-issues)
3. [Search Issues](#search-issues)
4. [Sync Issues](#sync-issues)
5. [Authentication Issues](#authentication-issues)
6. [LLM/Chat Issues](#llmchat-issues)
7. [Kubernetes Issues](#kubernetes-issues)
8. [Performance Issues](#performance-issues)

---

## Service Issues

### Service Won't Start

**Symptoms**: Container exits immediately or health check fails.

**Check logs**:
```bash
# Docker Compose
docker-compose logs api-gateway

# Kubernetes
kubectl logs -f deployment/api-gateway -n ai-search
```

**Common causes**:

1. **Missing environment variables**
   ```
   Error: MONGODB_URI is required
   ```
   **Solution**: Ensure all required environment variables are set in `.env` or K8s secrets.

2. **Port already in use**
   ```
   Error: Address already in use
   ```
   **Solution**: Stop conflicting service or change port:
   ```bash
   lsof -i :8000  # Find process
   kill <PID>     # Stop it
   ```

3. **Dependency not ready**
   ```
   Error: Connection refused to redis:6379
   ```
   **Solution**: Ensure Redis is running before other services:
   ```bash
   docker-compose up -d redis
   # Wait, then start other services
   docker-compose up -d
   ```

---

### Service Returns 503 Unavailable

**Symptoms**: API returns "Service unavailable" errors.

**Check**:
```bash
# Check service health
curl http://localhost:8000/health

# Check dependent service
curl http://localhost:8004/health  # search-service
```

**Solutions**:
1. Restart the failing service
2. Check network connectivity between services
3. Verify service URLs in configuration

---

### High Memory Usage

**Symptoms**: Container OOM killed or slow responses.

**Check**:
```bash
docker stats
# Or in K8s
kubectl top pods -n ai-search
```

**Solutions**:
1. Increase memory limits in docker-compose or K8s
2. Add more replicas and reduce per-pod limits
3. Check for memory leaks in application code

---

## Database Issues

### MongoDB Connection Failed

**Symptoms**:
```
Error: Connection to MongoDB failed
pymongo.errors.ServerSelectionTimeoutError
```

**Causes and Solutions**:

1. **IP not whitelisted**
   - Go to MongoDB Atlas → Network Access
   - Add your IP address or `0.0.0.0/0` for development

2. **Wrong connection string**
   - Verify `MONGODB_URI` format:
   ```
   mongodb+srv://user:password@cluster.mongodb.net/database?retryWrites=true&w=majority
   ```

3. **DNS resolution failed** (in Kubernetes)
   ```bash
   kubectl run debug --rm -it --image=curlimages/curl -- nslookup cluster.mongodb.net
   ```
   **Solution**: Ensure DNS is working in cluster

4. **Certificate issues**
   - Try adding `tlsAllowInvalidCertificates=true` temporarily for debugging

---

### Redis Connection Failed

**Symptoms**:
```
Error: Connection refused redis:6379
redis.exceptions.ConnectionError
```

**Solutions**:

1. **Check Redis is running**:
   ```bash
   docker-compose ps redis
   kubectl get pods -l app=redis -n ai-search
   ```

2. **Verify Redis URL**:
   ```bash
   # Should be redis://redis:6379/0 in Docker
   # Or redis://redis.ai-search:6379/0 in K8s
   ```

3. **Test connection**:
   ```bash
   docker-compose exec redis redis-cli ping
   # Should return: PONG
   ```

---

### Query Returns No Results

**Symptoms**: Search returns empty results for queries that should match.

**Debug steps**:

1. **Check if data exists**:
   ```bash
   mongosh "mongodb+srv://..." --eval "db.code_chunks.countDocuments()"
   ```

2. **Check embeddings**:
   ```bash
   mongosh "mongodb+srv://..." --eval "db.code_chunks.countDocuments({embedding: {\$ne: null}})"
   ```

3. **Verify indexes exist**:
   - Go to MongoDB Atlas → Search
   - Ensure `code_vector_index` and `code_search_index` exist

---

## Search Issues

### Search Returns "Index not found"

**Symptoms**:
```
Error: $vectorSearch index 'code_vector_index' not found
```

**Solution**: Create the required indexes. See [docs/atlas-indexes.md](../atlas-indexes.md).

---

### Low Search Relevance

**Symptoms**: Search results don't match query well.

**Solutions**:

1. **Enable reranking**:
   ```json
   {"query": "...", "rerank": true}
   ```

2. **Use hybrid search**:
   ```json
   {"query": "...", "search_type": "hybrid"}
   ```

3. **Check embedding quality**:
   - Ensure chunks aren't too long (max 512 tokens recommended)
   - Verify correct language detection

4. **Adjust search weights** (in config):
   ```yaml
   SEARCH_VECTOR_WEIGHT: 1.0
   SEARCH_TEXT_WEIGHT: 0.8
   ```

---

### Search Times Out

**Symptoms**: Search requests timeout after 30 seconds.

**Solutions**:

1. **Reduce numCandidates**:
   - Lower `SEARCH_NUM_CANDIDATES_MULTIPLIER` in config

2. **Add filters** to reduce search space:
   ```json
   {
     "query": "...",
     "filters": {"languages": ["python"], "repositories": ["RepoName"]}
   }
   ```

3. **Check MongoDB Atlas performance**:
   - Upgrade cluster tier if needed
   - Check for slow queries in Atlas UI

---

## Sync Issues

### "Sync Already Pending" Error

**Symptoms**:
```
Error 409: Sync already pending
```

**Cause**: Stale sync jobs blocking new syncs.

**Solution**: The GitHub Sync Service includes automatic stale job detection:

- **Active Detection**: Jobs with no progress updates for 3 minutes are automatically marked as failed
- **Legacy Fallback**: Jobs without `updated_at` field are cleaned up after 30 minutes
- **Background Monitor**: Runs every 60 seconds to detect stale jobs

Check active jobs:
```bash
curl http://localhost:8001/jobs/active
```

Manually trigger cleanup:
```bash
curl -X POST http://localhost:8001/cleanup
```

If issues persist, manual MongoDB cleanup:
```bash
mongosh "mongodb+srv://..." --eval "
  db.sync_jobs.updateMany(
    {status: {\$in: ['pending', 'running']}},
    {\$set: {status: 'failed', error_message: 'Manual cleanup', completed_at: new Date()}}
  )
"
```

---

### Sync Stuck at 0%

**Symptoms**: Repository sync starts but progress stays at 0%.

**Causes**:

1. **GitHub token invalid**:
   ```bash
   curl -H "Authorization: token $GITHUB_TOKEN" https://api.github.com/user
   ```

2. **Repository is private** and token lacks access

3. **GitHub Sync Service not processing jobs**:
   ```bash
   docker-compose logs github-sync-service
   ```

---

### Sync Fails with "Repository not found"

**Symptoms**: Sync job fails immediately.

**Solutions**:

1. **Verify repository exists** in GitHub
2. **Check repository ID format**:
   - Should be a valid MongoDB ObjectId
3. **Ensure repository was discovered**:
   ```bash
   curl http://localhost:8000/api/v1/repositories/$TOKEN | jq
   ```

---

### Files Not Being Indexed

**Symptoms**: Sync completes but file_count is 0.

**Check**:
1. Repository has supported file extensions
2. Files aren't in excluded directories (`node_modules`, `.git`, etc.)
3. Files aren't larger than 500KB

**Supported extensions**: `.py`, `.js`, `.ts`, `.java`, `.cpp`, `.go`, `.rs`, etc.

---

## Authentication Issues

### "Invalid token" Error

**Symptoms**:
```
Error 401: Invalid or expired token
```

**Causes**:

1. **Token expired** (15 min default)
   - Use refresh token to get new access token

2. **Wrong JWT secret**
   - Ensure `JWT_SECRET_KEY` is same across all services

3. **Token malformed**
   - Verify Authorization header format: `Bearer <token>`

---

### Can't Create API Key

**Symptoms**: API key creation fails.

**Solutions**:

1. Ensure user is authenticated with JWT token
2. Check MongoDB connection
3. Verify user document exists

---

### Login Returns 401 for Valid Credentials

**Check**:
1. User exists in database
2. Password hash is correct
3. User account is active (`is_active: true`)

```bash
mongosh "mongodb+srv://..." --eval "
  db.users.findOne({email: 'user@example.com'})
"
```

---

## LLM/Chat Issues

### Chat Returns Generic Error

**Symptoms**: Chat response is "I encountered an error..."

**Check chat service logs**:
```bash
docker-compose logs chat-service
```

**Common causes**:

1. **LLM API key invalid**:
   - Verify `LLM_ANTHROPIC_API_KEY` or `LLM_OPENAI_API_KEY`

2. **LLM provider unavailable**:
   - Check API status pages

3. **Context too long**:
   - Reduce `max_results` in chat context settings

---

### Ollama Not Responding

**Symptoms**: Chat fails when using Ollama provider.

**Check**:
```bash
# For GPU Ollama outside K8s
curl http://localhost:11435/api/tags

# Check if model is loaded
make gpu-ollama-status
```

**Solutions**:

1. **Start Ollama**:
   ```bash
   make gpu-ollama-start
   ```

2. **Pull model**:
   ```bash
   docker exec ollama-gpu ollama pull qwen2.5-coder:7b
   ```

3. **Verify URL** in config matches Ollama location:
   - GPU outside K8s: `http://host.docker.internal:11435`
   - CPU in K8s: `http://ollama:11434`

---

### Chat Response Missing Citations

**Symptoms**: AI responds but no code citations shown.

**Causes**:
1. Search returned no relevant results
2. Citation extraction failed
3. Database IDs mismatch

**Debug**: Check chat service logs for search results.

---

## Kubernetes Issues

### Pods Stuck in Pending

**Symptoms**: Pods never reach Running state.

**Check**:
```bash
kubectl describe pod <pod-name> -n ai-search
```

**Common causes**:

1. **Insufficient resources**:
   ```
   Warning  FailedScheduling  Insufficient cpu/memory
   ```
   **Solution**: Reduce resource requests or add nodes

2. **Image pull failed**:
   ```
   Warning  Failed  Failed to pull image
   ```
   **Solution**: Verify image exists and credentials

3. **PVC not bound**:
   **Solution**: Check storage class and PVC status

---

### ImagePullBackOff

**Symptoms**:
```
Error: ImagePullBackOff
```

**Solutions**:

1. **Docker Desktop K8s**: Load images into cluster:
   ```bash
   kind load docker-image ai-search/api-gateway:latest --name desktop
   ```

2. **Cloud K8s**: Push to registry:
   ```bash
   docker push <registry>/ai-search/api-gateway:latest
   ```

3. **Private registry**: Create imagePullSecret

---

### Service Not Accessible

**Symptoms**: Can't reach service from outside cluster.

**Check**:
```bash
kubectl get svc -n ai-search
kubectl get ingress -n ai-search
```

**Solutions**:

1. **Port-forward for testing**:
   ```bash
   kubectl port-forward svc/api-gateway 8080:8080 -n ai-search
   ```

2. **Check ingress controller** is installed

3. **Verify LoadBalancer** got external IP:
   ```bash
   kubectl get svc api-gateway -n ai-search
   ```

---

### HPA Not Scaling

**Symptoms**: Pods don't scale despite high load.

**Check**:
```bash
kubectl get hpa -n ai-search
kubectl describe hpa api-gateway-hpa -n ai-search
```

**Solutions**:

1. **Install metrics-server**:
   ```bash
   kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
   ```

2. **Check resource requests** are defined on pods

---

## Performance Issues

### Slow Response Times

**General debugging**:

1. **Check which service is slow**:
   ```bash
   # Time each endpoint
   time curl http://localhost:8000/health
   time curl http://localhost:8004/health
   ```

2. **Check database**:
   - MongoDB Atlas → Performance Advisor
   - Look for slow queries

3. **Check embedding service**:
   - Voyage AI API latency
   - Batch size settings

---

### High CPU Usage

**Check**:
```bash
docker stats
# Or
kubectl top pods -n ai-search
```

**Solutions**:
1. Scale horizontally (add replicas)
2. Optimize code (profile with py-spy)
3. Add caching for repeated queries

---

### Memory Leaks

**Symptoms**: Memory usage grows continuously.

**Debug**:
1. Check for unclosed connections
2. Review async task cleanup
3. Monitor with memory profiler

---

## Quick Diagnostic Commands

```bash
# Check all service health
for port in 8000 8001 8002 8003 8004 8005 8006; do
  echo "Port $port: $(curl -s http://localhost:$port/health | jq -r .status)"
done

# Check database connectivity
mongosh "mongodb+srv://..." --eval "db.adminCommand('ping')"

# Check Redis
docker-compose exec redis redis-cli ping

# View recent errors in all logs
docker-compose logs --tail=100 | grep -i error

# Kubernetes: Check all pod status
kubectl get pods -n ai-search -o wide

# Kubernetes: Recent events
kubectl get events -n ai-search --sort-by='.lastTimestamp' | tail -20
```
