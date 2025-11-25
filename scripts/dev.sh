#!/bin/bash
# =============================================================================
# FPL Optimizer - Development Environment (One-Execute Script)
# =============================================================================
# Usage: ./scripts/dev.sh [command]
#
# Commands:
#   start     - Start backend and frontend (default)
#   backend   - Start backend only
#   frontend  - Start frontend only
#   test      - Run all tests
#   train     - Train ML models locally
#   setup     - Initial setup only
#   clean     - Clean build artifacts
#
# =============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_ROOT"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_success() { echo -e "${GREEN}[SUCCESS]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# =============================================================================
# Environment Setup
# =============================================================================
setup_env() {
    log_info "Setting up development environment..."
    
    # Create .env if not exists
    if [ ! -f .env ]; then
        if [ -f config/env.dev ]; then
            cp config/env.dev .env
            log_success "Created .env from config/env.dev"
        fi
    fi
    
    # Set environment
    export ENV=dev
    export PYTHONPATH="$PROJECT_ROOT/backend/optimizer/src:$PROJECT_ROOT/backend/lambdas/api:$PROJECT_ROOT/backend/config:$PROJECT_ROOT/backend/ml:$PYTHONPATH"
}

# =============================================================================
# Python Setup
# =============================================================================
setup_python() {
    log_info "Setting up Python environment..."
    
    # Check Python version
    if ! command -v python3 &> /dev/null; then
        log_error "Python 3 is not installed"
        exit 1
    fi
    
    PYTHON_VERSION=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
    log_info "Python version: $PYTHON_VERSION"
    
    # Create virtual environment if not exists
    if [ ! -d ".venv" ]; then
        log_info "Creating virtual environment..."
        python3 -m venv .venv
    fi
    
    # Activate virtual environment
    source .venv/bin/activate
    
    # Install dependencies
    log_info "Installing Python dependencies..."
    pip install --upgrade pip -q
    pip install -e backend/optimizer -q
    pip install -r backend/lambdas/api/requirements.txt -q
    
    log_success "Python environment ready"
}

# =============================================================================
# Node.js Setup
# =============================================================================
setup_node() {
    log_info "Setting up Node.js environment..."
    
    # Check Node.js
    if ! command -v node &> /dev/null; then
        log_error "Node.js is not installed"
        exit 1
    fi
    
    NODE_VERSION=$(node -v)
    log_info "Node.js version: $NODE_VERSION"
    
    # Install frontend dependencies
    cd frontend/webapp
    if [ ! -d "node_modules" ]; then
        log_info "Installing npm dependencies..."
        npm install
    fi
    cd "$PROJECT_ROOT"
    
    log_success "Node.js environment ready"
}

# =============================================================================
# Start Backend
# =============================================================================
start_backend() {
    log_info "Starting backend API server..."
    source .venv/bin/activate
    export PYTHONPATH="$PROJECT_ROOT/backend/optimizer/src:$PROJECT_ROOT/backend/lambdas/api:$PROJECT_ROOT/backend/config:$PROJECT_ROOT/backend/ml:$PYTHONPATH"
    export ENV=dev
    
    cd backend/lambdas/api
    uvicorn app:app --reload --host 0.0.0.0 --port 8001
}

# =============================================================================
# Start Frontend
# =============================================================================
start_frontend() {
    log_info "Starting frontend dev server..."
    cd frontend/webapp
    VITE_ENV=dev npm run dev
}

# =============================================================================
# Start Both
# =============================================================================
start_all() {
    log_info "Starting FPL Optimizer (Development Mode)"
    echo ""
    
    # Ensure models exist before starting
    ensure_models
    
    log_info "Backend will be available at: http://localhost:8001"
    log_info "Frontend will be available at: http://localhost:5173"
    echo ""
    
    # Start backend in background
    (start_backend) &
    BACKEND_PID=$!
    
    # Wait for backend to start
    sleep 3
    
    # Start frontend in foreground
    start_frontend
    
    # Cleanup on exit
    trap "kill $BACKEND_PID 2>/dev/null" EXIT
}

# =============================================================================
# Run Tests
# =============================================================================
run_tests() {
    log_info "Running tests..."
    source .venv/bin/activate
    export PYTHONPATH="$PROJECT_ROOT/backend/optimizer/src:$PROJECT_ROOT/backend/lambdas/api:$PYTHONPATH"
    
    cd backend
    python -m pytest tests/ -v --cov=optimizer
    
    log_success "Tests completed"
}

# =============================================================================
# Train ML Models
# =============================================================================
train_ml() {
    log_info "Training ML models (dev mode)..."
    source .venv/bin/activate
    export PYTHONPATH="$PROJECT_ROOT/backend/optimizer/src:$PROJECT_ROOT/backend/lambdas/api:$PROJECT_ROOT/backend/config:$PROJECT_ROOT/backend/ml:$PROJECT_ROOT/backend:$PYTHONPATH"
    export ML_TRAINING_ENV=local
    export ML_SAMPLE_FRACTION=0.1
    export ML_TRAINING_EPOCHS=50
    
    cd "$PROJECT_ROOT/backend"
    
    log_info "Fetching latest FPL data and training model..."
    python -m ml.training --env local --output-dir models --fetch-data
    
    log_success "Training completed! Model saved to backend/models/xpts/latest/"
}

# =============================================================================
# Ensure Models Exist
# =============================================================================
ensure_models() {
    source .venv/bin/activate
    export PYTHONPATH="$PROJECT_ROOT/backend/optimizer/src:$PROJECT_ROOT/backend/lambdas/api:$PROJECT_ROOT/backend/config:$PROJECT_ROOT/backend/ml:$PROJECT_ROOT/backend:$PYTHONPATH"
    
    MODEL_PATH="$PROJECT_ROOT/backend/models/xpts/latest/model.joblib"
    
    if [ -f "$MODEL_PATH" ]; then
        log_info "ML model found at $MODEL_PATH"
        return 0
    fi
    
    log_warn "No trained ML model found. Training now..."
    train_ml
}

# =============================================================================
# Clean
# =============================================================================
clean() {
    log_info "Cleaning build artifacts..."
    
    rm -rf backend/lambdas/ingest_fpl/*.zip
    rm -rf backend/lambdas/sm_feature_launcher/*.zip
    rm -rf frontend/webapp/dist
    rm -rf backend/models
    find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
    find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
    find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null || true
    
    log_success "Cleaned"
}

# =============================================================================
# Full Setup
# =============================================================================
full_setup() {
    log_info "Running full development setup..."
    echo ""
    
    setup_env
    setup_python
    setup_node
    
    # Train ML models
    log_info "Setting up ML models..."
    ensure_models
    
    echo ""
    log_success "Development environment is ready!"
    echo ""
    echo "To start the application:"
    echo "  ./scripts/dev.sh start"
    echo ""
    echo "Or run components separately:"
    echo "  ./scripts/dev.sh backend"
    echo "  ./scripts/dev.sh frontend"
    echo ""
    echo "ML model location: backend/models/xpts/latest/"
}

# =============================================================================
# Main
# =============================================================================
COMMAND=${1:-start}

case $COMMAND in
    setup)
        full_setup
        ;;
    start)
        setup_env
        if [ ! -d ".venv" ]; then
            setup_python
            setup_node
        fi
        source .venv/bin/activate
        start_all
        ;;
    backend)
        setup_env
        source .venv/bin/activate 2>/dev/null || setup_python
        start_backend
        ;;
    frontend)
        setup_env
        start_frontend
        ;;
    test)
        setup_env
        source .venv/bin/activate 2>/dev/null || setup_python
        run_tests
        ;;
    train)
        setup_env
        source .venv/bin/activate 2>/dev/null || setup_python
        train_ml
        ;;
    clean)
        clean
        ;;
    *)
        echo "Usage: $0 {setup|start|backend|frontend|test|train|clean}"
        exit 1
        ;;
esac

