# LegalMind Backend - Complete Deployment Workflow Guide

**Version:** 1.0.0  
**Last Updated:** January 23, 2026  
**Status:** Production Ready

---

## Table of Contents

1. [Current Deployment Architecture](#current-deployment-architecture)
2. [Environment Variables & Configuration](#environment-variables--configuration)
3. [Deployment Methods](#deployment-methods)
4. [Quick Deployment Guides](#quick-deployment-guides)
5. [Updating Environment Variables](#updating-environment-variables)
6. [CI/CD Integration](#cicd-integration)
7. [Monitoring & Health Checks](#monitoring--health-checks)
8. [Rollback Procedures](#rollback-procedures)
9. [Improvements & Recommendations](#improvements--recommendations)
10. [Troubleshooting](#troubleshooting)

---

## Current Deployment Architecture

### System Overview

```
┌─────────────────────────────────────────────────┐
│         Docker Compose Orchestration            │
├─────────────────────────────────────────────────┤
│                                                 │
│  ┌──────────────────┐    ┌──────────────────┐  │
│  │   PostgreSQL     │    │   Qdrant Vector  │  │
│  │   (Port 5432)    │    │   (Port 6333)    │  │
│  │   Database       │    │   Database       │  │
│  └────────┬─────────┘    └────────┬─────────┘  │
│           │                       │            │
│           └───────────┬───────────┘            │
│                       │                        │
│                ┌──────▼──────┐                │
│                │  FastAPI    │                │
│                │  Backend    │                │
│                │  (Port 8000)│                │
│                └──────┬──────┘                │
│                       │                       │
│              (Environment Variables)          │
│   ANTHROPIC_API_KEY, MISTRAL_API_KEY, etc.   │
│                                              │
└─────────────────────────────────────────────────┘
```

### Service Dependencies

- **Backend** depends on: `qdrant`, `postgres` (health checks)
- **Qdrant**: Vector database for embeddings (port 6333, 6334)
- **PostgreSQL**: Relational database (port 5432)
- **Network**: `legalmind-network` (bridge driver)
- **Volumes**: `postgres_data`, `qdrant_data` (persistent storage)

---

## Environment Variables & Configuration

### Critical Environment Variables

These variables **MUST** be set before deployment:

| Variable | Purpose | Required | Example |
|----------|---------|----------|---------|
| `ANTHROPIC_API_KEY` | Claude LLM API Key | ✅ Yes | `sk-ant-v1-xxxxx` |
| `MISTRAL_API_KEY` | Embeddings API Key | ✅ Yes | `OHN8XXXXXXXX` |
| `POSTGRES_USER` | Database user | ✅ Yes | `postgres` |
| `POSTGRES_PASSWORD` | Database password | ✅ Yes | `SecurePassword123!` |
| `POSTGRES_DB` | Database name | ✅ Yes | `legalmind` |
| `DATABASE_URL` | SQLAlchemy connection | ✅ Yes | `postgresql://postgres:pass@postgres:5432/islamic_ai` |

### Optional Environment Variables

| Variable | Purpose | Default | Notes |
|----------|---------|---------|-------|
| `ANTHROPIC_MODEL` | Claude model version | `claude-sonnet-4-5-20250929` | Update to use newer versions |
| `SECRET_KEY` | JWT signing key | `dev-secret-key-change-in-production` | **Must change in production** |
| `CORS_ORIGINS` | CORS allowed origins | `http://localhost:3000,...` | Comma-separated list |
| `LANGSMITH_API_KEY` | LangSmith tracing | Empty | For debugging/monitoring |
| `LANGSMITH_TRACING` | Enable tracing | `false` | Set to `true` for debugging |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT expiry | `43200` | Default: 30 days |
| `GOOGLE_CLIENT_ID` | OAuth client ID | Empty | For Google authentication |

### Configuration File Locations

- **Main Config**: `core/config.py` - Pydantic settings with validation
- **Docker Config**: `docker-compose.yml` - Service definitions
- **Version File**: `version.py` - Current application version
- **Build File**: `Dockerfile` - Container image definition

---

## Deployment Methods

### Method 1: Docker Compose (Recommended for Development & Staging)

#### Prerequisites
- Docker and Docker Compose installed
- `.env` file with all required variables
- Network connectivity to external APIs

#### Step-by-Step Deployment

**1. Prepare Environment**

```bash
# Create .env file
cat > .env << EOF
# PostgreSQL Configuration
POSTGRES_USER=postgres
POSTGRES_PASSWORD=YOUR_SECURE_PASSWORD_HERE
POSTGRES_DB=legalmind

# API Keys (Required)
ANTHROPIC_API_KEY=sk-ant-v1-YOUR_KEY_HERE
MISTRAL_API_KEY=YOUR_MISTRAL_KEY_HERE

# Server Configuration
HOST=0.0.0.0
PORT=8000

# JWT Secret (Change in production!)
SECRET_KEY=your-super-secret-jwt-key-change-in-production

# CORS Origins
CORS_ORIGINS=http://localhost:3000,http://localhost:3001,http://your-frontend-domain.com

# Optional: Tracing
LANGSMITH_API_KEY=
LANGSMITH_TRACING=false
LANGSMITH_PROJECT=legalmind
EOF

# Secure the .env file
chmod 600 .env
```

**2. Start Services**

```bash
# Pull latest images
docker-compose pull

# Start all services (detached mode)
docker-compose up -d

# View logs
docker-compose logs -f backend

# Check status
docker-compose ps
```

**3. Verify Deployment**

```bash
# Check health endpoint
curl http://localhost:8000/health

# Check API documentation
# Visit: http://localhost:8000/docs
```

**4. Monitor Services**

```bash
# View all logs
docker-compose logs

# View specific service logs
docker-compose logs postgres
docker-compose logs qdrant
docker-compose logs backend

# Stream logs with timestamps
docker-compose logs -f --timestamps
```

#### Stopping Services

```bash
# Stop without removing containers
docker-compose stop

# Stop and remove containers (data persists)
docker-compose down

# Stop and remove everything including volumes
docker-compose down -v  # WARNING: Deletes data!
```

---

### Method 2: Kubernetes (Production)

#### Benefits
- Auto-scaling and load balancing
- Self-healing capabilities
- Rolling updates with zero downtime
- ConfigMaps for environment management

#### Prerequisites

- Kubernetes cluster (EKS, GKE, or self-hosted)
- kubectl CLI configured
- Docker image pushed to registry (Docker Hub, ECR, GCR)

#### Deployment Steps

**1. Create ConfigMap for non-sensitive variables**

```bash
kubectl create configmap legalmind-config \
  --from-literal=HOST=0.0.0.0 \
  --from-literal=PORT=8000 \
  --from-literal=CORS_ORIGINS="https://yourdomain.com" \
  --from-literal=ANTHROPIC_MODEL="claude-sonnet-4-5-20250929"
```

**2. Create Secret for sensitive variables**

```bash
kubectl create secret generic legalmind-secrets \
  --from-literal=ANTHROPIC_API_KEY="your-key" \
  --from-literal=MISTRAL_API_KEY="your-key" \
  --from-literal=SECRET_KEY="your-jwt-secret" \
  --from-literal=POSTGRES_PASSWORD="your-password"
```

**3. Apply Kubernetes manifests**

```bash
# Create namespace
kubectl create namespace islamic-ai

# Apply database and service deployments
kubectl apply -f kubernetes/postgres-statefulset.yaml
kubectl apply -f kubernetes/qdrant-deployment.yaml
kubectl apply -f kubernetes/backend-deployment.yaml
kubectl apply -f kubernetes/service.yaml
kubectl apply -f kubernetes/ingress.yaml

# Monitor rollout
kubectl rollout status deployment/backend -n islamic-ai
```

#### Example K8s Deployment Manifest

See `kubernetes/backend-deployment.yaml` (create if needed):

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: legalmind-backend
  namespace: islamic-ai
spec:
  replicas: 3
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  selector:
    matchLabels:
      app: islamic-ai-backend
  template:
    metadata:
      labels:
        app: legalmind-backend
    spec:
      containers:
      - name: backend
        image: your-registry/islamic-ai-backend:latest
        ports:
        - containerPort: 8000
        envFrom:
        - configMapRef:
            name: islamic-ai-config
        - secretRef:
            name: islamic-ai-secrets
        resources:
          requests:
            memory: "512Mi"
            cpu: "250m"
          limits:
            memory: "1Gi"
            cpu: "500m"
        livenessProbe:
          httpGet:
            path: /health
            port: 8000
          initialDelaySeconds: 30
          periodSeconds: 10
        readinessProbe:
          httpGet:
            path: /health
            port: 8000
          initialDelaySeconds: 10
          periodSeconds: 5
```

---

### Method 3: Direct Server Deployment (VPS/Dedicated)

#### Prerequisites
- Linux server (Ubuntu 22.04+ recommended)
- Python 3.12+ installed
- PostgreSQL and Qdrant running separately
- SSH access to server

#### Deployment Steps

**1. SSH into server**

```bash
ssh user@your-server-ip
```

**2. Clone repository and setup**

```bash
# Install dependencies
sudo apt-get update
sudo apt-get install -y git python3.12 python3.12-venv postgresql-client

# Clone repo
git clone https://github.com/mzm-moazam/islamic_ai_backend.git
cd islamic_ai_backend

# Create virtual environment
python3.12 -m venv venv
source venv/bin/activate

# Install Poetry
pip install poetry

# Install dependencies
poetry install --no-dev
```

**3. Configure environment**

```bash
# Copy example env
cp .env.example .env

# Edit with your values
nano .env

# Set secure permissions
chmod 600 .env
```

**4. Setup systemd service**

Create `/etc/systemd/system/islamic-ai-backend.service`:

```ini
[Unit]
Description=Islamic AI Backend FastAPI Server
After=network.target postgres.service qdrant.service

[Service]
Type=notify
User=www-data
WorkingDirectory=/home/deploy/islamic_ai_backend
Environment="PATH=/home/deploy/islamic_ai_backend/venv/bin"
ExecStart=/home/deploy/islamic_ai_backend/venv/bin/poetry run uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4
Restart=always
RestartSec=10
StandardOutput=append:/var/log/islamic-ai-backend.log
StandardError=append:/var/log/islamic-ai-backend-error.log

[Install]
WantedBy=multi-user.target
```

**5. Start service**

```bash
# Reload systemd
sudo systemctl daemon-reload

# Enable on boot
sudo systemctl enable islamic-ai-backend

# Start service
sudo systemctl start islamic-ai-backend

# Check status
sudo systemctl status islamic-ai-backend

# View logs
journalctl -u islamic-ai-backend -f
```

---

## Quick Deployment Guides

### 🚀 Production Deployment Checklist

```bash
# Pre-deployment tasks
☐ Update version in version.py
☐ Review all environment variables
☐ Run tests: poetry run pytest
☐ Update CHANGELOG.md
☐ Tag release: git tag v0.1.0
☐ Push to repository: git push && git push --tags

# Deployment
☐ Build Docker image: docker build -t islamic-ai-backend:0.1.0 .
☐ Push to registry: docker push your-registry/islamic-ai-backend:0.1.0
☐ Update docker-compose.yml with new image tag
☐ Pull latest images: docker-compose pull
☐ Start services: docker-compose up -d
☐ Verify health: curl http://localhost:8000/health
☐ Check logs: docker-compose logs backend

# Post-deployment
☐ Run smoke tests
☐ Monitor logs for errors
☐ Verify all endpoints accessible
☐ Check database connectivity
☐ Monitor API response times
```

### 📝 Minimal Deployment (Development)

```bash
# 1. Copy example env
cp .env.example .env

# 2. Edit .env with your keys
nano .env

# 3. Start Docker Compose
docker-compose up -d

# 4. Check it's running
curl http://localhost:8000/health
```

### 🔄 Update & Redeploy (Zero Downtime)

```bash
# 1. Make code changes and commit
git add .
git commit -m "feat: new feature description"
git push

# 2. Build new image
docker build -t islamic-ai-backend:latest .

# 3. For Docker Compose:
docker-compose up -d --build --no-deps backend

# 4. For Kubernetes (rolling update):
kubectl set image deployment/backend \
  backend=your-registry/islamic-ai-backend:latest \
  -n islamic-ai

# 5. Verify
kubectl rollout status deployment/backend -n islamic-ai
curl http://your-domain:8000/health
```

---

## Updating Environment Variables

### Scenario 1: Update API Keys (Docker Compose)

#### Without Restarting Services

⚠️ **Not possible with Docker Compose** - requires container restart to reload `.env`

#### With Service Restart

```bash
# 1. Edit .env file
nano .env

# Update the key:
# ANTHROPIC_API_KEY=new-key-here

# 2. Restart only backend container
docker-compose restart backend

# 3. Verify new key is loaded
docker-compose logs backend | grep "API"

# 4. Test connectivity
curl http://localhost:8000/health
```

### Scenario 2: Update Multiple Variables (Kubernetes)

```bash
# 1. Update ConfigMap
kubectl patch configmap islamic-ai-config \
  -p '{"data":{"CORS_ORIGINS":"https://newdomain.com"}}' \
  -n islamic-ai

# 2. Update Secrets
kubectl patch secret islamic-ai-secrets \
  -p '{"data":{"ANTHROPIC_API_KEY":"'$(echo -n 'new-key' | base64)'"}}'  \
  -n islamic-ai

# 3. Trigger rollout restart (force pod recreation)
kubectl rollout restart deployment/backend -n islamic-ai

# 4. Monitor
kubectl rollout status deployment/backend -n islamic-ai
```

### Scenario 3: Update Database Credentials

⚠️ **Breaking change** - requires data migration

```bash
# 1. Backup database
docker-compose exec postgres pg_dump -U postgres islamic_ai > backup.sql

# 2. Update credentials in .env
POSTGRES_PASSWORD=new-secure-password
DATABASE_URL=postgresql://postgres:new-secure-password@postgres:5432/islamic_ai

# 3. Update docker-compose.yml if hardcoded
# (It shouldn't be - use .env instead)

# 4. Stop services
docker-compose down

# 5. Recreate with new password (will lose data)
docker volume rm islamic-ai-backend_postgres_data  # WARNING!
docker-compose up -d

# 6. Or restore from backup
docker-compose up -d postgres
sleep 10
docker-compose exec -T postgres psql -U postgres < backup.sql
docker-compose up -d
```

### Scenario 4: Update LLM Model (Zero Downtime)

```bash
# 1. Update environment variable only
export ANTHROPIC_MODEL=claude-opus-4-1-20250805

# 2. For Docker Compose:
docker-compose exec -e ANTHROPIC_MODEL=claude-opus-4-1-20250805 backend bash

# Better: Update .env and restart
echo "ANTHROPIC_MODEL=claude-opus-4-1-20250805" >> .env
docker-compose restart backend

# 3. For Kubernetes:
kubectl set env deployment/backend \
  ANTHROPIC_MODEL=claude-opus-4-1-20250805 \
  -n islamic-ai

# 4. Verify new model in use
curl http://localhost:8000/docs  # Check startup logs
```

---

## CI/CD Integration

### GitHub Actions Pipeline

Create `.github/workflows/deploy.yml`:

```yaml
name: Deploy Islamic AI Backend

on:
  push:
    branches: [main, production]
    tags: ['v*']

env:
  REGISTRY: docker.io
  IMAGE_NAME: your-username/islamic-ai-backend

jobs:
  build-and-push:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      packages: write

    steps:
    - uses: actions/checkout@v3

    - name: Set up Docker Buildx
      uses: docker/setup-buildx-action@v2

    - name: Login to Docker Hub
      uses: docker/login-action@v2
      with:
        username: ${{ secrets.DOCKER_USERNAME }}
        password: ${{ secrets.DOCKER_PASSWORD }}

    - name: Extract metadata
      id: meta
      uses: docker/metadata-action@v4
      with:
        images: ${{ env.REGISTRY }}/${{ env.IMAGE_NAME }}
        tags: |
          type=ref,event=branch
          type=semver,pattern={{version}}
          type=semver,pattern={{major}}.{{minor}}

    - name: Build and push
      uses: docker/build-push-action@v4
      with:
        context: .
        push: ${{ github.event_name != 'pull_request' }}
        tags: ${{ steps.meta.outputs.tags }}
        labels: ${{ steps.meta.outputs.labels }}

  deploy:
    needs: build-and-push
    runs-on: ubuntu-latest
    if: github.ref_type == 'tag'

    steps:
    - uses: actions/checkout@v3

    - name: Deploy to Kubernetes
      run: |
        # Install kubectl
        curl -LO "https://dl.k8s.io/release/$(curl -L -s https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
        chmod +x kubectl

        # Configure kubeconfig
        echo "${{ secrets.KUBE_CONFIG }}" | base64 -d > kubeconfig
        export KUBECONFIG=kubeconfig

        # Update image
        kubectl set image deployment/backend \
          backend=${{ env.REGISTRY }}/${{ env.IMAGE_NAME }}:${{ github.ref_name }} \
          -n islamic-ai

        # Monitor rollout
        kubectl rollout status deployment/backend -n islamic-ai

    - name: Verify deployment
      run: |
        curl -f http://your-api-domain/health || exit 1
```

### GitLab CI/CD Pipeline

Create `.gitlab-ci.yml`:

```yaml
stages:
  - test
  - build
  - deploy

variables:
  DOCKER_DRIVER: overlay2
  DOCKER_TLS_CERTDIR: "/certs"

test:
  stage: test
  image: python:3.12
  script:
    - pip install poetry
    - poetry install
    - poetry run pytest --cov=. --cov-report=xml
  artifacts:
    reports:
      coverage_report:
        coverage_format: cobertura
        path: coverage.xml

build:
  stage: build
  image: docker:latest
  services:
    - docker:dind
  script:
    - docker login -u $CI_REGISTRY_USER -p $CI_REGISTRY_PASSWORD $CI_REGISTRY
    - docker build -t $CI_REGISTRY_IMAGE:$CI_COMMIT_SHA .
    - docker push $CI_REGISTRY_IMAGE:$CI_COMMIT_SHA
    - docker tag $CI_REGISTRY_IMAGE:$CI_COMMIT_SHA $CI_REGISTRY_IMAGE:latest
    - docker push $CI_REGISTRY_IMAGE:latest

deploy:
  stage: deploy
  image: bitnami/kubectl:latest
  script:
    - kubectl config use-context $KUBE_CONTEXT
    - kubectl set image deployment/backend backend=$CI_REGISTRY_IMAGE:$CI_COMMIT_SHA -n islamic-ai
    - kubectl rollout status deployment/backend -n islamic-ai
  only:
    - tags
```

---

## Monitoring & Health Checks

### Health Check Endpoint

**Endpoint**: `GET /health`

**Response**:
```json
{
  "status": "healthy",
  "timestamp": "2025-01-23T10:30:00Z",
  "version": "0.1.0",
  "services": {
    "database": "connected",
    "qdrant": "connected",
    "anthropic": "configured"
  }
}
```

### Docker Compose Health Check

Already configured in `docker-compose.yml`:

```yaml
healthcheck:
  test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
  interval: 30s
  timeout: 10s
  retries: 3
  start_period: 40s
```

### Monitoring Setup

#### Prometheus + Grafana (Docker Compose)

Add to `docker-compose.yml`:

```yaml
  prometheus:
    image: prom/prometheus:latest
    ports:
      - "9090:9090"
    volumes:
      - ./prometheus.yml:/etc/prometheus/prometheus.yml
      - prometheus_data:/prometheus
    networks:
      - islamic-ai-network

  grafana:
    image: grafana/grafana:latest
    ports:
      - "3000:3000"
    environment:
      - GF_SECURITY_ADMIN_PASSWORD=admin
    volumes:
      - grafana_data:/var/lib/grafana
    networks:
      - islamic-ai-network
```

#### Logging with ELK Stack

```yaml
  elasticsearch:
    image: docker.elastic.co/elasticsearch/elasticsearch:8.0.0
    environment:
      - xpack.security.enabled=false
    ports:
      - "9200:9200"

  kibana:
    image: docker.elastic.co/kibana/kibana:8.0.0
    ports:
      - "5601:5601"
```

### Log Management

**View logs in real-time:**

```bash
# Docker Compose
docker-compose logs -f backend

# Kubernetes
kubectl logs -f deployment/backend -n islamic-ai

# Systemd
journalctl -u islamic-ai-backend -f
```

**Structured logging (already implemented with Loguru):**

```python
from loguru import logger

logger.info("Service started")
logger.warning("API rate limit approaching")
logger.error("Database connection failed")
```

---

## Rollback Procedures

### Scenario 1: Rollback Docker Compose

```bash
# 1. Check image history
docker images | grep islamic-ai-backend

# 2. Stop current deployment
docker-compose down

# 3. Edit docker-compose.yml to use previous image tag
# Change: image: islamic-ai-backend:0.2.0
# To:     image: islamic-ai-backend:0.1.0

# 4. Restart with old version
docker-compose up -d

# 5. Verify
docker-compose logs backend
curl http://localhost:8000/health
```

### Scenario 2: Rollback Kubernetes

```bash
# 1. Check rollout history
kubectl rollout history deployment/backend -n islamic-ai

# 2. View specific revision details
kubectl rollout history deployment/backend --revision=2 -n islamic-ai

# 3. Rollback to previous version
kubectl rollout undo deployment/backend -n islamic-ai

# 4. Rollback to specific revision
kubectl rollout undo deployment/backend --to-revision=2 -n islamic-ai

# 5. Monitor rollout
kubectl rollout status deployment/backend -n islamic-ai

# 6. Verify
curl http://your-api-domain/health
```

### Scenario 3: Database Rollback

```bash
# 1. List available backups
ls -la /backups/

# 2. Restore from backup
docker-compose exec -T postgres psql -U postgres islamic_ai < /backups/backup-2025-01-23.sql

# 3. Verify data integrity
docker-compose exec postgres psql -U postgres -c "SELECT COUNT(*) FROM users;"
```

---

## Improvements & Recommendations

### 🎯 Short-term Improvements (Next Sprint)

1. **Automated Backups**
   ```bash
   # Create backup script: scripts/backup.sh
   docker-compose exec -T postgres pg_dump -U postgres islamic_ai | \
     gzip > "backups/backup-$(date +%Y-%m-%d_%H-%M-%S).sql.gz"
   ```

2. **Health Check Enhancement**
   - Add dependency checks (DB, Qdrant, APIs)
   - Include metrics (response time, memory usage)
   - Implement graceful shutdown handlers

3. **Environment Variable Validation**
   ```python
   # In core/config.py
   @field_validator('anthropic_api_key')
   def validate_anthropic_key(v):
       if not v or v == 'dev-key':
           raise ValueError('Invalid Anthropic API key')
       return v
   ```

4. **Secrets Management**
   - Use HashiCorp Vault for production
   - Implement AWS Secrets Manager rotation
   - Separate dev/staging/prod secrets

5. **Environment File Encryption**
   ```bash
   # Use git-crypt or SOPS
   git-crypt init
   git-crypt add-user your-key-id
   ```

### 📈 Medium-term Improvements (Next Quarter)

1. **Docker Multi-stage Build**
   ```dockerfile
   # Reduce image size from 500MB → 150MB
   FROM python:3.12-slim as builder
   # ... build stage
   
   FROM python:3.12-slim
   # ... runtime stage
   ```

2. **Blue-Green Deployment**
   ```bash
   # Deploy new version alongside old version
   # Switch traffic after verification
   docker-compose -f docker-compose.blue.yml up -d
   # Verify
   docker-compose -f docker-compose.green.yml up -d
   ```

3. **Auto-scaling Policy**
   ```yaml
   # Kubernetes HPA
   apiVersion: autoscaling/v2
   kind: HorizontalPodAutoscaler
   metadata:
     name: backend-hpa
   spec:
     scaleTargetRef:
       apiVersion: apps/v1
       kind: Deployment
       name: backend
     minReplicas: 2
     maxReplicas: 10
     metrics:
     - type: Resource
       resource:
         name: cpu
         target:
           type: Utilization
           averageUtilization: 70
   ```

4. **Canary Deployments**
   - Use Istio/Flagger for gradual rollouts
   - Route 10% → 50% → 100% traffic
   - Automatic rollback on errors

5. **Database Connection Pooling**
   ```python
   # Add PgBouncer for connection pooling
   services:
     pgbouncer:
       image: pgbouncer:latest
       environment:
         - PGBOUNCER_POOL_MODE=transaction
       ports:
         - "6432:6432"
   ```

### 🚀 Long-term Strategy (6-12 months)

1. **Infrastructure as Code (Terraform)**
   ```hcl
   # Deploy entire infrastructure
   terraform apply
   ```

2. **Service Mesh (Istio/Linkerd)**
   - Advanced traffic management
   - Security policies
   - Distributed tracing

3. **Event-driven Architecture**
   - Add message queue (RabbitMQ, Kafka)
   - Decouple services
   - Handle peak loads better

4. **Database Replication**
   - PostgreSQL streaming replication
   - Hot standby for HA
   - Read replicas for scaling

5. **CDN & Caching**
   - CloudFlare for static assets
   - Redis cache for API responses
   - Reduce API latency

### 📊 Monitoring Enhancements

```yaml
# Add comprehensive monitoring
monitoring:
  prometheus:
    - Query latency
    - Error rates
    - Database connection pool
    - Memory usage
  
  grafana:
    - Custom dashboards
    - Alert rules
    - SLA tracking
  
  jaeger:
    - Distributed tracing
    - Bottleneck identification
    - Request flow visualization
```

---

## Troubleshooting

### Issue 1: Backend Container Not Starting

**Symptoms:**
```
ERROR: Backend container exits with code 1
```

**Diagnosis:**
```bash
# Check logs
docker-compose logs backend

# Common causes:
# 1. Missing environment variables
# 2. Database connection failed
# 3. Invalid API keys
```

**Solutions:**

```bash
# 1. Verify .env file exists
test -f .env && echo "✅ .env exists" || echo "❌ .env missing"

# 2. Check all required variables
grep "ANTHROPIC_API_KEY\|MISTRAL_API_KEY" .env

# 3. Verify database is running
docker-compose ps postgres

# 4. Test database connection
docker-compose exec backend \
  python -c "from core.database import engine; engine.connect()"

# 5. Check logs with timestamps
docker-compose logs backend --timestamps
```

### Issue 2: Database Connection Timeout

**Symptoms:**
```
psycopg2.OperationalError: could not connect to server
```

**Solutions:**

```bash
# 1. Verify PostgreSQL is running
docker-compose ps postgres

# 2. Check database is ready
docker-compose exec postgres pg_isready -U postgres

# 3. Check DATABASE_URL in .env
echo $DATABASE_URL

# 4. Test connection from backend
docker-compose exec backend psql -h postgres -U postgres -d islamic_ai -c "SELECT 1;"

# 5. Restart PostgreSQL
docker-compose restart postgres
sleep 10
docker-compose up -d
```

### Issue 3: Qdrant Vector DB Not Responding

**Symptoms:**
```
Connection refused to qdrant:6333
```

**Solutions:**

```bash
# 1. Check Qdrant status
curl http://localhost:6333/health

# 2. Verify network connectivity
docker-compose exec backend curl qdrant:6333/health

# 3. Check logs
docker-compose logs qdrant

# 4. Restart Qdrant
docker-compose restart qdrant

# 5. Verify storage
docker volume ls | grep qdrant_data
```

### Issue 4: API Keys Invalid or Expired

**Symptoms:**
```
401 Unauthorized: Invalid API key
```

**Solutions:**

```bash
# 1. Verify keys in .env
nano .env

# 2. Check if key is actually set (not empty)
docker-compose exec backend \
  python -c "from core.config import settings; \
  print('Anthropic:', len(settings.anthropic_api_key), 'chars')"

# 3. Test key validity (if API supports it)
curl -H "Authorization: Bearer YOUR_KEY" \
  https://api.anthropic.com/v1/models

# 4. Update key in .env and restart
nano .env
docker-compose restart backend
```

### Issue 5: High Memory/CPU Usage

**Symptoms:**
```
Backend container consuming 100% CPU or >1GB memory
```

**Solutions:**

```bash
# 1. Monitor resource usage
docker stats islamic-ai-backend

# 2. Check for infinite loops or memory leaks
docker-compose logs backend | grep -i "error\|exception"

# 3. Profile application
docker-compose exec backend \
  python -m cProfile -s cumtime main.py

# 4. Scale horizontally (Docker Compose limitation)
# Use Kubernetes for auto-scaling

# 5. Set resource limits in docker-compose.yml:
services:
  backend:
    deploy:
      resources:
        limits:
          cpus: '1'
          memory: 1G
        reservations:
          cpus: '0.5'
          memory: 512M
```

### Issue 6: Zero Downtime Deployment Failed

**Symptoms:**
```
Brief API downtime during update
```

**Solutions:**

```bash
# 1. Use Kubernetes rolling updates (built-in)
kubectl set image deployment/backend \
  backend=new-image:tag -n islamic-ai
kubectl rollout status deployment/backend -n islamic-ai

# 2. Implement circuit breaker pattern
# (Add in requirements)
pip install tenacity

# 3. Configure connection draining
# (Already in Uvicorn with graceful shutdown)

# 4. Pre-warm new instances
# Add startup scripts to verify connectivity
```

### Issue 7: Port Already in Use

**Symptoms:**
```
Error: bind: address already in use
```

**Solutions:**

```bash
# Find process using port 8000
lsof -i :8000

# Kill it (use with caution)
kill -9 <PID>

# Or change port in .env
PORT=8001
docker-compose up -d

# Or use docker network to isolate ports
docker-compose down
docker-compose up -d
```

---

## Quick Reference

### Essential Commands

```bash
# Docker Compose
docker-compose up -d                    # Start services
docker-compose down                     # Stop services
docker-compose logs -f backend          # View logs
docker-compose ps                       # Status
docker-compose restart backend          # Restart service

# Kubernetes
kubectl apply -f deployment.yaml        # Deploy
kubectl get pods -n islamic-ai          # List pods
kubectl logs <pod-name> -n islamic-ai   # View logs
kubectl rollout status deployment/backend -n islamic-ai  # Status

# Database
poetry run python manage_migrations.py  # Run migrations
docker-compose exec postgres pg_dump -U postgres islamic_ai > backup.sql  # Backup

# Testing
poetry run pytest                       # Run tests
poetry run pytest --cov=.              # With coverage
```

### Environment Files

- **Development**: `.env.example`
- **Production**: `.env` (secure, not in git)
- **CI/CD**: Use secrets management (GitHub Secrets, GitLab Variables)

### Documentation References

- [FastAPI Deployment](https://fastapi.tiangolo.com/deployment/)
- [Docker Compose Reference](https://docs.docker.com/compose/compose-file/)
- [Kubernetes Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)
- [PostgreSQL Backup & Restore](https://www.postgresql.org/docs/current/backup.html)

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0.0 | 2025-01-23 | Initial deployment workflow documentation |

---

## Support & Contact

For deployment issues or questions:
- GitHub Issues: [islamic_ai_backend/issues](https://github.com/mzm-moazam/islamic_ai_backend/issues)
- Email: dev.rehmanali@gmail.com
- Documentation: See [ARCHITECTURE.md](ARCHITECTURE.md) and [README.md](README.md)

---

**Last Updated:** January 23, 2026  
**Status:** Production Ready ✅
