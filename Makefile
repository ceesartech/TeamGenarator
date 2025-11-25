# FPL Optimizer Makefile
# Commands for development, building, and deployment
# 
# Environment Support:
#   - dev:   Local development (default)
#   - gamma: Pre-production / staging
#   - prod:  Production (AWS)

.PHONY: help install dev test lint build deploy clean train

# Default target
help:
	@echo "FPL Optimizer - Available Commands"
	@echo ""
	@echo "Development (Local):"
	@echo "  make install          - Install all dependencies"
	@echo "  make dev              - Run both backend and frontend locally"
	@echo "  make dev-backend      - Run backend API locally"
	@echo "  make dev-frontend     - Run frontend dev server"
	@echo ""
	@echo "Gamma Environment:"
	@echo "  make gamma-up         - Start gamma environment (docker-compose)"
	@echo "  make gamma-down       - Stop gamma environment"
	@echo "  make gamma-logs       - View gamma container logs"
	@echo "  make train-ml-gamma   - Run ML training for gamma"
	@echo ""
	@echo "Production (AWS):"
	@echo "  make deploy-prod      - Deploy to production"
	@echo "  make train-ml-prod    - Trigger production ML training"
	@echo ""
	@echo "Testing:"
	@echo "  make test             - Run all tests"
	@echo "  make test-backend     - Run backend tests"
	@echo "  make test-frontend    - Run frontend tests"
	@echo "  make lint             - Run linters"
	@echo ""
	@echo "Building:"
	@echo "  make build            - Build all components"
	@echo "  make build-api        - Build API Lambda container"
	@echo "  make build-optimizer  - Build Optimizer Lambda container"
	@echo "  make build-frontend   - Build frontend for production"
	@echo ""
	@echo "ML Training:"
	@echo "  make train-ml-dev     - Train models locally (10% data)"
	@echo "  make train-ml-gamma   - Train models for gamma (50% data)"
	@echo "  make train-ml-prod    - Trigger production training"
	@echo ""
	@echo "Utilities:"
	@echo "  make clean            - Clean build artifacts"
	@echo "  make format           - Format code"
	@echo "  make setup-env        - Create .env files from templates"

# ============ Environment Variables ============

ENV ?= dev
export ENV

# ============ Installation ============

install: install-backend install-frontend

install-backend:
	@echo "Installing backend dependencies..."
	pip install -e backend/optimizer
	pip install -r backend/lambdas/api/requirements.txt
	pip install -r backend/lambdas/ingest_fpl/requirements.txt

install-frontend:
	@echo "Installing frontend dependencies..."
	cd frontend/webapp && npm install

# ============ Development (Local) ============

dev-backend:
	@echo "Starting backend API server (ENV=dev)..."
	cd backend/lambdas/api && \
		PYTHONPATH=../../optimizer/src:. \
		ENV=dev \
		uvicorn app:app --reload --host 0.0.0.0 --port 8001

dev-frontend:
	@echo "Starting frontend dev server..."
	cd frontend/webapp && VITE_ENV=dev npm run dev

dev:
	@echo "Starting both backend and frontend (dev mode)..."
	make -j2 dev-backend dev-frontend

# ============ Gamma Environment ============

gamma-up:
	@echo "Starting gamma environment..."
	docker-compose -f deploy/gamma/docker-compose.yml up -d
	@echo ""
	@echo "Gamma environment started!"
	@echo "  API:      http://localhost:8001"
	@echo "  Frontend: http://localhost:3000"
	@echo "  MinIO:    http://localhost:9001"
	@echo "  Postgres: localhost:5432"

gamma-down:
	@echo "Stopping gamma environment..."
	docker-compose -f deploy/gamma/docker-compose.yml down

gamma-logs:
	docker-compose -f deploy/gamma/docker-compose.yml logs -f

gamma-restart:
	docker-compose -f deploy/gamma/docker-compose.yml restart

gamma-build:
	@echo "Building gamma containers..."
	docker-compose -f deploy/gamma/docker-compose.yml build

# ============ Testing ============

test: test-backend test-frontend

test-backend:
	@echo "Running backend tests..."
	cd backend && python -m pytest tests/ -v --cov=optimizer --cov=lambdas

test-frontend:
	@echo "Running frontend tests..."
	cd frontend/webapp && npm test 2>/dev/null || echo "No frontend tests configured"

lint: lint-backend lint-frontend

lint-backend:
	@echo "Linting backend..."
	cd backend && python -m flake8 optimizer lambdas config ml --max-line-length=120 --ignore=E501,W503 || true
	cd backend && python -m mypy optimizer --ignore-missing-imports || true

lint-frontend:
	@echo "Linting frontend..."
	cd frontend/webapp && npm run lint || true

format:
	@echo "Formatting code..."
	cd backend && python -m black optimizer lambdas config ml 2>/dev/null || true
	cd backend && python -m isort optimizer lambdas config ml 2>/dev/null || true
	cd frontend/webapp && npm run format 2>/dev/null || true

# ============ Building ============

build: build-api build-optimizer build-frontend

build-api:
	@echo "Building API Lambda container..."
	docker build -t fpl-optimizer-api:latest \
		-f backend/lambdas/api/Dockerfile \
		backend/

build-optimizer:
	@echo "Building Optimizer Lambda container..."
	docker build -t fpl-optimizer-optimize:latest \
		-f backend/lambdas/optimize_squad/Dockerfile \
		backend/

build-training:
	@echo "Building ML Training container..."
	docker build -t fpl-optimizer-training:latest \
		-f deploy/gamma/Dockerfile.training \
		backend/

build-frontend:
	@echo "Building frontend for production..."
	cd frontend/webapp && npm run build

build-frontend-gamma:
	@echo "Building frontend for gamma..."
	cd frontend/webapp && VITE_ENV=gamma npm run build

build-ingest:
	@echo "Packaging ingest Lambda..."
	cd backend/lambdas/ingest_fpl && \
		pip install -r requirements.txt -t . && \
		zip -r ingest_fpl.zip .

build-feature-launcher:
	@echo "Packaging feature launcher Lambda..."
	cd backend/lambdas/sm_feature_launcher && \
		pip install -r requirements.txt -t . && \
		zip -r sm_feature_launcher.zip .

# ============ ML Training ============

# Local development training (fast, 10% data)
train-ml-dev:
	@echo "Training ML models locally (dev mode: 10% data)..."
	cd backend && \
		PYTHONPATH=optimizer/src:lambdas/api:ml:. \
		ML_TRAINING_ENV=local \
		ML_SAMPLE_FRACTION=0.1 \
		ML_TRAINING_EPOCHS=50 \
		python -m ml.training \
			--env local \
			--data data/features.parquet \
			--output-dir models \
			--model-name xpts

# Gamma training (moderate, 50% data)
train-ml-gamma:
	@echo "Training ML models for gamma (50% data)..."
	cd backend && \
		PYTHONPATH=optimizer/src:lambdas/api:ml:. \
		ML_TRAINING_ENV=gamma \
		ML_SAMPLE_FRACTION=0.5 \
		ML_TRAINING_EPOCHS=50 \
		python -m ml.training \
			--env gamma \
			--data data/features.parquet \
			--output-dir models \
			--model-name xpts

# Production training (full data, via Step Functions)
train-ml-prod:
	@echo "Triggering production ML training via Step Functions..."
	aws stepfunctions start-execution \
		--state-machine-arn arn:aws:states:us-east-1:$(AWS_ACCOUNT_ID):stateMachine:fpl-optimizer-prod-training-pipeline \
		--name "manual-training-$$(date +%Y%m%d-%H%M%S)"
	@echo "Training pipeline triggered! Monitor in AWS Console."

# Legacy training commands (for compatibility)
train-xpts:
	@echo "Training xPts model locally..."
	$(MAKE) train-ml-dev

train-minutes:
	@echo "Training minutes model locally..."
	cd backend && \
		PYTHONPATH=optimizer/src:. \
		python -m ml.training \
			--env local \
			--data data/features.parquet \
			--output-dir models \
			--model-name minutes

# ============ Deployment ============

deploy-infra:
	@echo "Deploying Terraform infrastructure..."
	cd infrastructure/terraform && \
		terraform init && \
		terraform apply

deploy-infra-prod:
	@echo "Deploying production infrastructure..."
	cd infrastructure/terraform/environments/prod && \
		terraform init && \
		terraform plan -out=tfplan && \
		terraform apply tfplan

deploy-lambdas: build-api build-optimizer
	@echo "Pushing Lambda containers to ECR..."
	@echo "Note: Configure ECR_REPO and AWS_REGION environment variables"
	aws ecr get-login-password --region $(AWS_REGION) | \
		docker login --username AWS --password-stdin $(ECR_REPO)
	docker tag fpl-optimizer-api:latest $(ECR_REPO)/fpl-optimizer-api:latest
	docker push $(ECR_REPO)/fpl-optimizer-api:latest
	docker tag fpl-optimizer-optimize:latest $(ECR_REPO)/fpl-optimizer-optimize:latest
	docker push $(ECR_REPO)/fpl-optimizer-optimize:latest

deploy-prod: build deploy-infra-prod deploy-lambdas
	@echo "Production deployment complete!"

# ============ Utilities ============

clean:
	@echo "Cleaning build artifacts..."
	rm -rf backend/lambdas/ingest_fpl/*.zip
	rm -rf backend/lambdas/sm_feature_launcher/*.zip
	rm -rf frontend/webapp/dist
	rm -rf backend/models
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "node_modules" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null || true

docker-clean:
	docker rmi fpl-optimizer-api fpl-optimizer-optimize fpl-optimizer-training 2>/dev/null || true

setup-env:
	@echo "Creating .env files from templates..."
	@if [ ! -f .env ]; then cp config/env.$(ENV) .env; echo "Created .env from config/env.$(ENV)"; fi
	@if [ ! -f frontend/webapp/.env ]; then echo "VITE_ENV=$(ENV)" > frontend/webapp/.env; fi
	@echo "Done! Edit the .env files with your configuration."

# Show current environment
show-env:
	@echo "Current environment: $(ENV)"
	@echo ""
	@echo "To change environment:"
	@echo "  make dev ENV=gamma"
	@echo "  make train-ml-gamma"
	@echo "  make deploy-prod"
