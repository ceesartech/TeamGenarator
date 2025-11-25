#!/bin/bash
#
# FPL Optimizer - Run Script
# This script starts the development servers for the FPL Optimizer
#

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

print_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
print_success() { echo -e "${GREEN}[SUCCESS]${NC} $1"; }
print_warning() { echo -e "${YELLOW}[WARNING]${NC} $1"; }
print_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# Get the project root directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

# Default ports
BACKEND_PORT=8001
FRONTEND_PORT=3000

# Usage information
usage() {
    echo "Usage: $0 [command]"
    echo ""
    echo "Commands:"
    echo "  backend    Start only the backend API server"
    echo "  frontend   Start only the frontend development server"
    echo "  both       Start both backend and frontend (default)"
    echo "  help       Show this help message"
    echo ""
    echo "Options:"
    echo "  --backend-port PORT   Backend port (default: 8001)"
    echo "  --frontend-port PORT  Frontend port (default: 3000)"
    echo ""
}

# Activate virtual environment
activate_venv() {
    if [ -d "$PROJECT_ROOT/.venv" ]; then
        source "$PROJECT_ROOT/.venv/bin/activate"
        print_success "Virtual environment activated"
    else
        print_warning "No virtual environment found. Running with system Python."
        print_info "Run ./scripts/setup.sh first to create a virtual environment."
    fi
}

# Start backend
start_backend() {
    print_info "Starting backend API server on port $BACKEND_PORT..."
    
    activate_venv
    
    cd "$PROJECT_ROOT/backend/lambdas/api"
    
    # Add optimizer to Python path
    export PYTHONPATH="$PROJECT_ROOT/backend/optimizer/src:$PYTHONPATH"
    
    # Load environment variables if .env exists
    if [ -f ".env" ]; then
        export $(grep -v '^#' .env | xargs)
    fi
    
    print_info "API Documentation: http://localhost:$BACKEND_PORT/docs"
    print_info "Health Check: http://localhost:$BACKEND_PORT/health"
    echo ""
    
    # Start uvicorn
    python -m uvicorn app:app --reload --host 0.0.0.0 --port $BACKEND_PORT
}

# Start frontend
start_frontend() {
    if ! command -v npm &> /dev/null; then
        print_error "npm is required to run the frontend"
        exit 1
    fi
    
    print_info "Starting frontend development server on port $FRONTEND_PORT..."
    
    cd "$PROJECT_ROOT/frontend/webapp"
    
    # Create .env if it doesn't exist
    if [ ! -f ".env" ]; then
        echo "VITE_API_BASE=http://localhost:$BACKEND_PORT" > .env
    fi
    
    print_info "Frontend: http://localhost:$FRONTEND_PORT"
    echo ""
    
    # Start Vite dev server
    npm run dev -- --port $FRONTEND_PORT
}

# Start both backend and frontend
start_both() {
    print_info "Starting FPL Optimizer (backend + frontend)..."
    echo ""
    
    # Start backend in background
    (start_backend) &
    BACKEND_PID=$!
    
    # Wait a moment for backend to start
    sleep 3
    
    # Start frontend in background
    (start_frontend) &
    FRONTEND_PID=$!
    
    # Trap to kill both processes on exit
    trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null" EXIT
    
    print_success "Both servers started!"
    print_info "Backend API: http://localhost:$BACKEND_PORT"
    print_info "Frontend: http://localhost:$FRONTEND_PORT"
    print_info "API Docs: http://localhost:$BACKEND_PORT/docs"
    echo ""
    print_info "Press Ctrl+C to stop both servers"
    
    # Wait for both processes
    wait
}

# Parse command line arguments
COMMAND="both"

while [[ $# -gt 0 ]]; do
    case $1 in
        backend)
            COMMAND="backend"
            shift
            ;;
        frontend)
            COMMAND="frontend"
            shift
            ;;
        both)
            COMMAND="both"
            shift
            ;;
        help|--help|-h)
            usage
            exit 0
            ;;
        --backend-port)
            BACKEND_PORT="$2"
            shift 2
            ;;
        --frontend-port)
            FRONTEND_PORT="$2"
            shift 2
            ;;
        *)
            print_error "Unknown option: $1"
            usage
            exit 1
            ;;
    esac
done

# Execute command
case $COMMAND in
    backend)
        start_backend
        ;;
    frontend)
        start_frontend
        ;;
    both)
        start_both
        ;;
esac

