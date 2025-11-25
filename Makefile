# FPL Optimizer Makefile
# Commands for development, building, and deployment

.PHONY: help install dev-backend dev-frontend dev test lint build deploy clean

# Default target
help:
	@echo "FPL Optimizer - Available Commands"
	@echo ""
	@echo "Development:"
	@echo "  make install          - Install all dependencies"
	@echo "  make dev-backend      - Run backend API locally"
	@echo "  make dev-frontend     - Run frontend dev server"
	@echo "  make dev              - Run both backend and frontend"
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
	@echo "  make train-xpts       - Train xPts model locally"
	@echo "  make train-minutes    - Train minutes model locally"
	@echo ""
	@echo "Deployment:"
	@echo "  make deploy-infra     - Deploy Terraform infrastructure"
	@echo "  make deploy-lambdas   - Deploy Lambda functions"
	@echo "  make deploy           - Full deployment"
	@echo ""
	@echo "Utilities:"
	@echo "  make clean            - Clean build artifacts"
	@echo "  make format           - Format code"

# ============ Installation ============

install: install-backend install-frontend

install-backend:
	@echo "Installing backend dependencies..."
	cd backend/optimizer && pip install -e .
	cd backend/lambdas/api && pip install -r requirements.txt
	cd backend/lambdas/ingest_fpl && pip install -r requirements.txt

install-frontend:
	@echo "Installing frontend dependencies..."
	cd frontend/webapp && npm install

# ============ Development ============

dev-backend:
	@echo "Starting backend API server..."
	cd backend/lambdas/api && uvicorn app:app --reload --host 0.0.0.0 --port 8000

dev-frontend:
	@echo "Starting frontend dev server..."
	cd frontend/webapp && npm run dev

dev:
	@echo "Starting both backend and frontend..."
	make -j2 dev-backend dev-frontend

# ============ Testing ============

test: test-backend test-frontend

test-backend:
	@echo "Running backend tests..."
	cd backend && python -m pytest tests/ -v --cov=optimizer --cov=lambdas

test-frontend:
	@echo "Running frontend tests..."
	cd frontend/webapp && npm test

lint: lint-backend lint-frontend

lint-backend:
	@echo "Linting backend..."
	cd backend && python -m flake8 optimizer lambdas --max-line-length=120
	cd backend && python -m mypy optimizer lambdas --ignore-missing-imports

lint-frontend:
	@echo "Linting frontend..."
	cd frontend/webapp && npm run lint

format:
	@echo "Formatting code..."
	cd backend && python -m black optimizer lambdas
	cd backend && python -m isort optimizer lambdas
	cd frontend/webapp && npm run format 2>/dev/null || true

# ============ Building ============

build: build-api build-optimizer build-frontend

build-api:
	@echo "Building API Lambda container..."
	docker build -t fpl-optimizer-api \
		-f backend/lambdas/api/Dockerfile \
		backend/

build-optimizer:
	@echo "Building Optimizer Lambda container..."
	docker build -t fpl-optimizer-optimize \
		-f backend/lambdas/optimize_squad/Dockerfile \
		backend/

build-frontend:
	@echo "Building frontend for production..."
	cd frontend/webapp && npm run build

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

train-xpts:
	@echo "Training xPts model locally..."
	cd backend/sagemaker/training && \
		python train_xpts_xgb.py --local-dev --output-dir ../../models/xpts

train-minutes:
	@echo "Training minutes model locally..."
	cd backend/sagemaker/training && \
		python train_minutes_xgb.py --local-dev --output-dir ../../models/minutes

# ============ Deployment ============

deploy-infra:
	@echo "Deploying Terraform infrastructure..."
	cd infrastructure/terraform && \
		terraform init && \
		terraform apply

deploy-lambdas: build-api build-optimizer
	@echo "Pushing Lambda containers to ECR..."
	@echo "Note: Configure ECR_REPO and AWS_REGION environment variables"
	aws ecr get-login-password --region $(AWS_REGION) | \
		docker login --username AWS --password-stdin $(ECR_REPO)
	docker tag fpl-optimizer-api:latest $(ECR_REPO)/fpl-optimizer-api:latest
	docker push $(ECR_REPO)/fpl-optimizer-api:latest
	docker tag fpl-optimizer-optimize:latest $(ECR_REPO)/fpl-optimizer-optimize:latest
	docker push $(ECR_REPO)/fpl-optimizer-optimize:latest

deploy: deploy-infra deploy-lambdas
	@echo "Deployment complete!"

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

# Docker cleanup
docker-clean:
	docker rmi fpl-optimizer-api fpl-optimizer-optimize 2>/dev/null || true

# Local environment setup
setup-env:
	@echo "Creating .env files from examples..."
	cp frontend/webapp/.env.example frontend/webapp/.env 2>/dev/null || true
	@echo "Done! Edit the .env files with your configuration."

