# FPL Optimizer - Deployment Guide

This guide covers deploying the FPL Optimizer across three environments:
- **dev**: Local development
- **gamma**: Pre-production (low-cost cloud platforms)
- **prod**: Production (AWS)

## Environment Model

| Environment | Purpose | Infrastructure | ML Training | Cost |
|-------------|---------|----------------|-------------|------|
| **dev** | Local development | Docker/localhost | 10% data, CPU | Free |
| **gamma** | Pre-production testing | Render/Railway/Fly.io | 50% data, CPU | ~$0-20/mo |
| **prod** | Production | AWS (Lambda, SageMaker) | 100% data, GPU | ~$50-200/mo |

## Configuration

### Environment Variables

Configuration is loaded from environment variables. Templates are in `config/`:

```bash
# Set up environment files
cp config/env.dev .env          # For local dev
cp config/env.gamma .env        # For gamma
cp config/env.prod .env         # For prod
```

Key variables:

| Variable | Description | Example |
|----------|-------------|---------|
| `ENV` | Environment name | `dev`, `gamma`, `prod` |
| `DB_TYPE` | Database type | `local`, `postgres`, `dynamodb` |
| `STORAGE_TYPE` | Storage backend | `local`, `minio`, `s3` |
| `ML_TRAINING_ENV` | ML environment | `local`, `gamma`, `prod` |
| `ML_SAMPLE_FRACTION` | Data sampling | `0.1` (10%), `0.5`, `1.0` |

---

## Dev Environment

### Prerequisites

- Python 3.12+
- Node.js 20+
- Docker (optional, for gamma testing)

### Quick Start

```bash
# Install dependencies
make install

# Start both backend and frontend
make dev

# Or run separately:
make dev-backend   # API on http://localhost:8001
make dev-frontend  # UI on http://localhost:3000
```

### Local ML Training

```bash
# Train with 10% data (fast iteration)
make train-ml-dev
```

---

## Gamma Environment

Gamma is a pre-production environment that mirrors prod topology on low-cost platforms.

### Option 1: Local Docker (Testing)

```bash
# Start gamma stack locally
make gamma-up

# View logs
make gamma-logs

# Stop
make gamma-down
```

This starts:
- **API**: http://localhost:8001
- **Frontend**: http://localhost:3000
- **PostgreSQL**: localhost:5432
- **MinIO** (S3): http://localhost:9001

### Option 2: Render.com

1. Fork/connect your repo to Render
2. Create a new Blueprint deployment
3. Select `deploy/gamma/render.yaml`
4. Configure secrets in Render dashboard

**Free Tier Includes:**
- 750 hours/month web services
- 90-day PostgreSQL (1GB)
- Static site hosting

### Option 3: Railway

```bash
# Install Railway CLI
npm install -g @railway/cli

# Deploy
railway login
railway init
railway up
```

### Option 4: Fly.io

```bash
# Install Fly CLI
curl -L https://fly.io/install.sh | sh

# Deploy
fly launch --config deploy/gamma/fly.toml
fly postgres create --name fpl-optimizer-db-gamma
fly postgres attach fpl-optimizer-db-gamma
fly deploy
```

**Free Tier Includes:**
- 3 shared-cpu VMs (256MB each)
- 3GB persistent storage

### Gamma ML Training

```bash
# Run training with 50% data
make train-ml-gamma
```

Or trigger via CI:
1. Push to `gamma` branch
2. CI will run training job

---

## Production Environment (AWS)

### Prerequisites

- AWS account (dedicated for prod)
- Terraform 1.7+
- AWS CLI configured

### AWS Services Used

| Service | Purpose | Cost Optimization |
|---------|---------|-------------------|
| Lambda | API, optimization | Pay-per-request |
| API Gateway | HTTP routing | Free tier: 1M requests |
| DynamoDB | Data storage | Pay-per-request |
| S3 | Data, models | Lifecycle policies |
| SageMaker | ML training | Spot instances |
| Step Functions | Orchestration | Pay-per-transition |
| CloudWatch | Logging | 14-day retention |
| Secrets Manager | Credentials | Per-secret pricing |

### Initial Setup

1. **Create Terraform State Backend**

```bash
# Create S3 bucket for state
aws s3 mb s3://fpl-optimizer-terraform-state

# Create DynamoDB table for locks
aws dynamodb create-table \
  --table-name fpl-optimizer-terraform-locks \
  --attribute-definitions AttributeName=LockID,AttributeType=S \
  --key-schema AttributeName=LockID,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST
```

2. **Configure Secrets**

```bash
# Store FPL credentials in Secrets Manager
aws secretsmanager create-secret \
  --name /fpl-optimizer/prod/fpl-credentials \
  --secret-string '{"email":"your@email.com","password":"xxx","team_id":"123456"}'
```

3. **Deploy Infrastructure**

```bash
cd infrastructure/terraform/environments/prod

# Initialize
terraform init

# Review plan
terraform plan -var-file="terraform.tfvars"

# Apply
terraform apply -var-file="terraform.tfvars"
```

### Deployment

```bash
# Full production deployment
make deploy-prod
```

This will:
1. Build Docker images
2. Push to ECR
3. Apply Terraform changes
4. Update Lambda functions
5. Deploy frontend to S3/CloudFront

### Production ML Training

Training runs automatically on schedule (weekly by default).

To trigger manually:

```bash
make train-ml-prod
```

Or via AWS Console → Step Functions → Start Execution.

### Cost Optimization

1. **Lambda**
   - Reserved concurrency limits
   - Function timeout optimization

2. **SageMaker**
   - Spot instances (up to 70% savings)
   - Right-sized instances
   - Consider Savings Plans for consistent workloads

3. **S3**
   - Lifecycle policies archive old data
   - Intelligent-Tiering for variable access patterns

4. **DynamoDB**
   - Pay-per-request billing
   - TTL for automatic cleanup

---

## CI/CD Pipeline

### Branch Strategy

| Branch | Environment | Action |
|--------|-------------|--------|
| `feature/*` | - | Tests only |
| `develop` | dev | Tests + build |
| `gamma` | gamma | Deploy to gamma |
| `main` | prod | Deploy to prod |

### GitHub Secrets Required

For gamma (container platforms):
- `GAMMA_API_URL`: Gamma API endpoint
- `RENDER_API_KEY` / `RAILWAY_TOKEN` / `FLY_API_TOKEN`

For prod (AWS):
- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`
- `AWS_REGION`
- `PROD_API_URL`
- `FRONTEND_BUCKET`
- `CLOUDFRONT_DISTRIBUTION_ID`
- `TRAINING_PIPELINE_ARN`

### Deployment Workflow

```yaml
# Gamma deployment (on push to gamma branch)
1. Run tests
2. Build frontend with VITE_ENV=gamma
3. Deploy to container platform

# Prod deployment (on push to main)
1. Run tests
2. Build and push Docker images to ECR
3. Apply Terraform changes
4. Update Lambda functions
5. Deploy frontend to S3
6. Invalidate CloudFront cache
```

---

## Monitoring

### Health Checks

- API: `GET /health`
- Frontend: `GET /health` (nginx)

### Logs

- **Dev**: stdout/console
- **Gamma**: Container platform logs
- **Prod**: CloudWatch Logs

### Alerts

- **Gamma**: Platform-specific alerts
- **Prod**: SNS topic → email

---

## Troubleshooting

### Common Issues

**1. API not starting**
```bash
# Check logs
make gamma-logs
# or
aws logs tail /aws/lambda/fpl-optimizer-prod-api --follow
```

**2. Database connection failed**
- Verify `DB_POSTGRES_HOST` and credentials
- Check security groups (prod)

**3. S3 access denied**
- Verify IAM role permissions
- Check bucket policy

**4. ML training failed**
- Check SageMaker logs in CloudWatch
- Verify input data exists in S3

### Support

- Open an issue on GitHub
- Check CloudWatch logs (prod)
- Review container logs (gamma)

