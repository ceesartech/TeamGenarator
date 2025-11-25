#!/bin/bash
#
# FPL Optimizer - Setup Script
# This script sets up the development environment for the FPL Optimizer
#

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Print with color
print_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
print_success() { echo -e "${GREEN}[SUCCESS]${NC} $1"; }
print_warning() { echo -e "${YELLOW}[WARNING]${NC} $1"; }
print_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# Get the project root directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

print_info "FPL Optimizer Setup Script"
print_info "Project root: $PROJECT_ROOT"
echo ""

# Check for required tools
check_requirements() {
    print_info "Checking requirements..."
    
    # Check Python
    if command -v python3 &> /dev/null; then
        PYTHON_VERSION=$(python3 --version 2>&1 | cut -d' ' -f2)
        print_success "Python $PYTHON_VERSION found"
    else
        print_error "Python 3 is required but not installed"
        exit 1
    fi
    
    # Check pip
    if command -v pip3 &> /dev/null || command -v pip &> /dev/null; then
        print_success "pip found"
    else
        print_error "pip is required but not installed"
        exit 1
    fi
    
    # Check Node.js (optional for frontend)
    if command -v node &> /dev/null; then
        NODE_VERSION=$(node --version)
        print_success "Node.js $NODE_VERSION found"
    else
        print_warning "Node.js not found - frontend will not be installed"
    fi
    
    # Check npm (optional for frontend)
    if command -v npm &> /dev/null; then
        NPM_VERSION=$(npm --version)
        print_success "npm $NPM_VERSION found"
    else
        print_warning "npm not found - frontend will not be installed"
    fi
    
    echo ""
}

# Create virtual environment
setup_venv() {
    print_info "Setting up Python virtual environment..."
    
    VENV_PATH="$PROJECT_ROOT/.venv"
    
    if [ -d "$VENV_PATH" ]; then
        print_warning "Virtual environment already exists at $VENV_PATH"
        read -p "Do you want to recreate it? (y/N): " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
            rm -rf "$VENV_PATH"
            python3 -m venv "$VENV_PATH"
            print_success "Virtual environment recreated"
        fi
    else
        python3 -m venv "$VENV_PATH"
        print_success "Virtual environment created at $VENV_PATH"
    fi
    
    # Activate virtual environment
    source "$VENV_PATH/bin/activate"
    print_success "Virtual environment activated"
    
    # Upgrade pip
    pip install --upgrade pip
    echo ""
}

# Install backend dependencies
install_backend() {
    print_info "Installing backend dependencies..."
    
    # Ensure venv is activated
    if [ -z "$VIRTUAL_ENV" ]; then
        source "$PROJECT_ROOT/.venv/bin/activate"
    fi
    
    # Install optimizer package
    print_info "Installing optimizer package..."
    cd "$PROJECT_ROOT/backend/optimizer"
    pip install -e .
    
    # Install API dependencies
    print_info "Installing API dependencies..."
    cd "$PROJECT_ROOT/backend/lambdas/api"
    pip install -r requirements.txt
    
    # Install ingest dependencies
    print_info "Installing ingest dependencies..."
    cd "$PROJECT_ROOT/backend/lambdas/ingest_fpl"
    pip install -r requirements.txt
    
    # Install test dependencies
    print_info "Installing test dependencies..."
    pip install pytest pytest-cov pytest-asyncio httpx
    
    cd "$PROJECT_ROOT"
    print_success "Backend dependencies installed"
    echo ""
}

# Install frontend dependencies
install_frontend() {
    if ! command -v npm &> /dev/null; then
        print_warning "Skipping frontend installation (npm not found)"
        return
    fi
    
    print_info "Installing frontend dependencies..."
    
    cd "$PROJECT_ROOT/frontend/webapp"
    
    # Install npm packages
    npm install
    
    cd "$PROJECT_ROOT"
    print_success "Frontend dependencies installed"
    echo ""
}

# Create environment files
create_env_files() {
    print_info "Creating environment configuration files..."
    
    # Backend .env
    BACKEND_ENV="$PROJECT_ROOT/backend/lambdas/api/.env"
    if [ ! -f "$BACKEND_ENV" ]; then
        cat > "$BACKEND_ENV" << EOF
# FPL Optimizer Backend Configuration

# Environment
ENVIRONMENT=development
DEBUG=true

# AWS (leave empty for local development)
AWS_REGION=us-east-1
DDB_TABLE=
RAW_BUCKET=
REFINED_BUCKET=
MODELS_BUCKET=

# FPL API
FPL_BASE_URL=https://fantasy.premierleague.com/api

# FPL Account (optional - for account operations)
# FPL_EMAIL=
# FPL_PASSWORD=
# FPL_TEAM_ID=

# Optimization defaults
DEFAULT_BUDGET=100.0
DEFAULT_HORIZON=6
DEFAULT_DISCOUNT=0.92
EOF
        print_success "Created backend .env file"
    else
        print_warning "Backend .env already exists, skipping"
    fi
    
    # Frontend .env
    FRONTEND_ENV="$PROJECT_ROOT/frontend/webapp/.env"
    if [ ! -f "$FRONTEND_ENV" ]; then
        cat > "$FRONTEND_ENV" << EOF
# FPL Optimizer Frontend Configuration
VITE_API_BASE=http://localhost:8001
EOF
        print_success "Created frontend .env file"
    else
        print_warning "Frontend .env already exists, skipping"
    fi
    
    echo ""
}

# Run tests
run_tests() {
    print_info "Running tests..."
    
    # Ensure venv is activated
    if [ -z "$VIRTUAL_ENV" ]; then
        source "$PROJECT_ROOT/.venv/bin/activate"
    fi
    
    cd "$PROJECT_ROOT/backend"
    
    # Add optimizer to path
    export PYTHONPATH="$PROJECT_ROOT/backend/optimizer/src:$PYTHONPATH"
    
    # Run pytest
    python -m pytest tests/ -v --tb=short || print_warning "Some tests failed or no tests found"
    
    cd "$PROJECT_ROOT"
    echo ""
}

# Print usage instructions
print_usage() {
    echo ""
    print_success "Setup complete!"
    echo ""
    echo "=============================================="
    echo "          FPL Optimizer - Quick Start        "
    echo "=============================================="
    echo ""
    echo "To activate the virtual environment:"
    echo "  source .venv/bin/activate"
    echo ""
    echo "To start the backend API:"
    echo "  ./scripts/run.sh backend"
    echo "  # Or manually:"
    echo "  cd backend/lambdas/api && uvicorn app:app --reload --port 8001"
    echo ""
    echo "To start the frontend:"
    echo "  ./scripts/run.sh frontend"
    echo "  # Or manually:"
    echo "  cd frontend/webapp && npm run dev"
    echo ""
    echo "To start both:"
    echo "  ./scripts/run.sh"
    echo ""
    echo "API will be available at: http://localhost:8001"
    echo "Frontend will be available at: http://localhost:3000"
    echo ""
    echo "API Documentation: http://localhost:8001/docs"
    echo ""
}

# Main setup flow
main() {
    cd "$PROJECT_ROOT"
    
    check_requirements
    setup_venv
    install_backend
    install_frontend
    create_env_files
    run_tests
    print_usage
}

# Run main function
main

