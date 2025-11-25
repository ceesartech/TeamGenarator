#!/bin/bash
# =============================================================================
# FPL Optimizer - Gamma Environment (One-Execute Script)
# =============================================================================
# Usage: ./scripts/gamma.sh [command]
#
# Commands:
#   start     - Start gamma environment with Docker (default)
#   stop      - Stop gamma environment
#   restart   - Restart gamma environment
#   logs      - View container logs
#   build     - Build gamma containers
#   train     - Run ML training (50% data)
#   deploy    - Deploy to cloud platform
#   clean     - Clean gamma resources
#   status    - Show gamma status
#
# Deployment targets:
#   ./scripts/gamma.sh deploy render    - Deploy to Render.com
#   ./scripts/gamma.sh deploy fly       - Deploy to Fly.io
#   ./scripts/gamma.sh deploy railway   - Deploy to Railway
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
CYAN='\033[0;36m'
NC='\033[0m'

log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_success() { echo -e "${GREEN}[SUCCESS]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# =============================================================================
# Check Prerequisites
# =============================================================================
check_docker() {
    if ! command -v docker &> /dev/null; then
        log_error "Docker is not installed"
        echo "Please install Docker: https://docs.docker.com/get-docker/"
        exit 1
    fi
    
    if ! docker info &> /dev/null; then
        log_error "Docker daemon is not running"
        echo "Please start Docker"
        exit 1
    fi
    
    if ! command -v docker-compose &> /dev/null && ! docker compose version &> /dev/null; then
        log_error "Docker Compose is not installed"
        exit 1
    fi
}

# Determine docker-compose command
get_compose_cmd() {
    if docker compose version &> /dev/null; then
        echo "docker compose"
    else
        echo "docker-compose"
    fi
}

# =============================================================================
# Environment Setup
# =============================================================================
setup_env() {
    export ENV=gamma
    
    # Create .env if not exists
    if [ ! -f .env ]; then
        if [ -f config/env.gamma ]; then
            cp config/env.gamma .env
            log_success "Created .env from config/env.gamma"
        fi
    fi
}

# =============================================================================
# Start Gamma (Docker)
# =============================================================================
start_gamma() {
    log_info "Starting gamma environment..."
    check_docker
    
    COMPOSE_CMD=$(get_compose_cmd)
    
    # Build if needed
    $COMPOSE_CMD -f deploy/gamma/docker-compose.yml build
    
    # Start services
    $COMPOSE_CMD -f deploy/gamma/docker-compose.yml up -d
    
    echo ""
    log_success "Gamma environment started!"
    echo ""
    echo -e "${CYAN}Services:${NC}"
    echo "  API:       http://localhost:8001"
    echo "  Frontend:  http://localhost:3000"
    echo "  MinIO:     http://localhost:9001 (admin:minioadmin/minioadmin)"
    echo "  Postgres:  localhost:5432 (fpl_user/fpl_password)"
    echo ""
    echo "Commands:"
    echo "  ./scripts/gamma.sh logs     - View logs"
    echo "  ./scripts/gamma.sh stop     - Stop environment"
    echo "  ./scripts/gamma.sh status   - Check status"
}

# =============================================================================
# Stop Gamma
# =============================================================================
stop_gamma() {
    log_info "Stopping gamma environment..."
    check_docker
    
    COMPOSE_CMD=$(get_compose_cmd)
    $COMPOSE_CMD -f deploy/gamma/docker-compose.yml down
    
    log_success "Gamma environment stopped"
}

# =============================================================================
# Restart Gamma
# =============================================================================
restart_gamma() {
    log_info "Restarting gamma environment..."
    stop_gamma
    start_gamma
}

# =============================================================================
# View Logs
# =============================================================================
view_logs() {
    check_docker
    COMPOSE_CMD=$(get_compose_cmd)
    $COMPOSE_CMD -f deploy/gamma/docker-compose.yml logs -f
}

# =============================================================================
# Build Containers
# =============================================================================
build_gamma() {
    log_info "Building gamma containers..."
    check_docker
    
    COMPOSE_CMD=$(get_compose_cmd)
    $COMPOSE_CMD -f deploy/gamma/docker-compose.yml build --no-cache
    
    log_success "Build completed"
}

# =============================================================================
# Show Status
# =============================================================================
show_status() {
    check_docker
    
    COMPOSE_CMD=$(get_compose_cmd)
    
    echo -e "${CYAN}Gamma Environment Status:${NC}"
    echo ""
    $COMPOSE_CMD -f deploy/gamma/docker-compose.yml ps
    echo ""
    
    # Health checks
    echo -e "${CYAN}Health Checks:${NC}"
    
    if curl -s http://localhost:8001/health > /dev/null 2>&1; then
        echo -e "  API:      ${GREEN}✓ Healthy${NC}"
    else
        echo -e "  API:      ${RED}✗ Not responding${NC}"
    fi
    
    if curl -s http://localhost:3000 > /dev/null 2>&1; then
        echo -e "  Frontend: ${GREEN}✓ Healthy${NC}"
    else
        echo -e "  Frontend: ${RED}✗ Not responding${NC}"
    fi
    
    if curl -s http://localhost:9000/minio/health/live > /dev/null 2>&1; then
        echo -e "  MinIO:    ${GREEN}✓ Healthy${NC}"
    else
        echo -e "  MinIO:    ${RED}✗ Not responding${NC}"
    fi
    
    if pg_isready -h localhost -p 5432 > /dev/null 2>&1; then
        echo -e "  Postgres: ${GREEN}✓ Healthy${NC}"
    else
        echo -e "  Postgres: ${YELLOW}? Unable to check${NC}"
    fi
}

# =============================================================================
# Train ML (Gamma)
# =============================================================================
train_gamma() {
    log_info "Running gamma ML training (50% data)..."
    
    # Option 1: Run in container
    if docker info &> /dev/null 2>&1; then
        check_docker
        COMPOSE_CMD=$(get_compose_cmd)
        
        log_info "Running training in Docker container..."
        $COMPOSE_CMD -f deploy/gamma/docker-compose.yml run --rm ml-trainer
    else
        # Option 2: Run locally with gamma config
        log_info "Docker not available, running locally with gamma config..."
        
        if [ ! -d ".venv" ]; then
            python3 -m venv .venv
            source .venv/bin/activate
            pip install -e backend/optimizer
            pip install -r backend/lambdas/api/requirements.txt
        else
            source .venv/bin/activate
        fi
        
        export PYTHONPATH="$PROJECT_ROOT/backend/optimizer/src:$PROJECT_ROOT/backend/lambdas/api:$PROJECT_ROOT/backend/config:$PROJECT_ROOT/backend/ml:$PYTHONPATH"
        export ML_TRAINING_ENV=gamma
        export ML_SAMPLE_FRACTION=0.5
        export ML_TRAINING_EPOCHS=50
        
        cd backend
        python -m ml.training --env gamma --data data/features.parquet --output-dir models
    fi
    
    log_success "Gamma training completed"
}

# =============================================================================
# Deploy to Cloud Platform
# =============================================================================
deploy_gamma() {
    PLATFORM=${1:-""}
    
    case $PLATFORM in
        render)
            deploy_render
            ;;
        fly)
            deploy_fly
            ;;
        railway)
            deploy_railway
            ;;
        *)
            echo "Usage: $0 deploy {render|fly|railway}"
            echo ""
            echo "Available platforms:"
            echo "  render   - Deploy to Render.com (uses render.yaml)"
            echo "  fly      - Deploy to Fly.io (uses fly.toml)"
            echo "  railway  - Deploy to Railway"
            exit 1
            ;;
    esac
}

deploy_render() {
    log_info "Deploying to Render.com..."
    
    if [ ! -f deploy/gamma/render.yaml ]; then
        log_error "render.yaml not found"
        exit 1
    fi
    
    echo ""
    echo "To deploy to Render:"
    echo "1. Go to https://dashboard.render.com"
    echo "2. Click 'New' → 'Blueprint'"
    echo "3. Connect your GitHub repo"
    echo "4. Select deploy/gamma/render.yaml"
    echo "5. Configure environment variables in Render dashboard"
    echo ""
    echo "Or use Render CLI:"
    echo "  render blueprint apply deploy/gamma/render.yaml"
}

deploy_fly() {
    log_info "Deploying to Fly.io..."
    
    if ! command -v flyctl &> /dev/null; then
        log_warn "Fly CLI not installed. Installing..."
        curl -L https://fly.io/install.sh | sh
        export PATH="$HOME/.fly/bin:$PATH"
    fi
    
    if ! flyctl auth whoami &> /dev/null; then
        log_info "Please login to Fly.io..."
        flyctl auth login
    fi
    
    # Create app if not exists
    if ! flyctl status --config deploy/gamma/fly.toml &> /dev/null; then
        log_info "Creating Fly.io app..."
        flyctl launch --config deploy/gamma/fly.toml --no-deploy
        
        # Create Postgres
        log_info "Creating Postgres database..."
        flyctl postgres create --name fpl-optimizer-db-gamma --region iad || true
        flyctl postgres attach fpl-optimizer-db-gamma || true
    fi
    
    # Deploy
    log_info "Deploying..."
    flyctl deploy --config deploy/gamma/fly.toml
    
    log_success "Deployed to Fly.io!"
    echo ""
    flyctl status --config deploy/gamma/fly.toml
}

deploy_railway() {
    log_info "Deploying to Railway..."
    
    if ! command -v railway &> /dev/null; then
        log_warn "Railway CLI not installed. Installing..."
        npm install -g @railway/cli
    fi
    
    if ! railway whoami &> /dev/null; then
        log_info "Please login to Railway..."
        railway login
    fi
    
    # Initialize if needed
    if [ ! -f .railway/config.json ]; then
        log_info "Initializing Railway project..."
        railway init
    fi
    
    # Deploy
    log_info "Deploying..."
    railway up
    
    log_success "Deployed to Railway!"
}

# =============================================================================
# Clean
# =============================================================================
clean_gamma() {
    log_info "Cleaning gamma resources..."
    
    if docker info &> /dev/null 2>&1; then
        COMPOSE_CMD=$(get_compose_cmd)
        
        # Stop and remove containers
        $COMPOSE_CMD -f deploy/gamma/docker-compose.yml down -v --remove-orphans
        
        # Remove images
        docker rmi fpl-optimizer-gamma-api fpl-optimizer-gamma-frontend 2>/dev/null || true
    fi
    
    log_success "Cleaned"
}

# =============================================================================
# Main
# =============================================================================
COMMAND=${1:-start}

case $COMMAND in
    start)
        setup_env
        start_gamma
        ;;
    stop)
        stop_gamma
        ;;
    restart)
        restart_gamma
        ;;
    logs)
        view_logs
        ;;
    build)
        build_gamma
        ;;
    status)
        show_status
        ;;
    train)
        train_gamma
        ;;
    deploy)
        deploy_gamma "$2"
        ;;
    clean)
        clean_gamma
        ;;
    *)
        echo "Usage: $0 {start|stop|restart|logs|build|status|train|deploy|clean}"
        echo ""
        echo "Commands:"
        echo "  start   - Start gamma environment with Docker"
        echo "  stop    - Stop gamma environment"
        echo "  restart - Restart gamma environment"
        echo "  logs    - View container logs"
        echo "  build   - Build gamma containers"
        echo "  status  - Show gamma status"
        echo "  train   - Run ML training (50% data)"
        echo "  deploy  - Deploy to cloud platform"
        echo "  clean   - Clean gamma resources"
        exit 1
        ;;
esac

