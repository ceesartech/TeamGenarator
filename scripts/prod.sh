#!/bin/bash
# =============================================================================
# FPL Optimizer - Production Environment (One-Execute Script)
# =============================================================================
# Usage: ./scripts/prod.sh [command]
#
# Commands:
#   deploy    - Full production deployment (default)
#   infra     - Deploy infrastructure only
#   lambdas   - Deploy Lambda functions only
#   frontend  - Deploy frontend only
#   train     - Trigger ML training pipeline
#   status    - Show deployment status
#   logs      - View CloudWatch logs
#   rollback  - Rollback to previous version
#
# Prerequisites:
#   - AWS CLI configured with appropriate credentials
#   - Terraform 1.7+
#   - Docker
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
# Configuration
# =============================================================================
AWS_REGION=${AWS_REGION:-"us-east-1"}
ENVIRONMENT="prod"
TF_DIR="infrastructure/terraform/environments/prod"

# =============================================================================
# Check Prerequisites
# =============================================================================
check_prerequisites() {
    log_info "Checking prerequisites..."
    
    # Check AWS CLI
    if ! command -v aws &> /dev/null; then
        log_error "AWS CLI is not installed"
        echo "Install: https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html"
        exit 1
    fi
    
    # Check AWS credentials
    if ! aws sts get-caller-identity &> /dev/null; then
        log_error "AWS credentials not configured or expired"
        echo "Run: aws configure"
        exit 1
    fi
    
    AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
    log_info "AWS Account: $AWS_ACCOUNT_ID"
    log_info "AWS Region: $AWS_REGION"
    
    # Check Terraform
    if ! command -v terraform &> /dev/null; then
        log_error "Terraform is not installed"
        echo "Install: https://developer.hashicorp.com/terraform/downloads"
        exit 1
    fi
    
    TF_VERSION=$(terraform version -json | python3 -c "import sys,json; print(json.load(sys.stdin)['terraform_version'])" 2>/dev/null || terraform version | head -1)
    log_info "Terraform: $TF_VERSION"
    
    # Check Docker
    if ! command -v docker &> /dev/null; then
        log_error "Docker is not installed"
        exit 1
    fi
    
    if ! docker info &> /dev/null; then
        log_error "Docker daemon is not running"
        exit 1
    fi
    
    log_success "Prerequisites check passed"
}

# =============================================================================
# Environment Setup
# =============================================================================
setup_env() {
    export ENV=prod
    export AWS_REGION
    export AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
    
    # Create .env if not exists
    if [ ! -f .env ]; then
        if [ -f config/env.prod ]; then
            cp config/env.prod .env
            log_success "Created .env from config/env.prod"
        fi
    fi
}

# =============================================================================
# Deploy Infrastructure
# =============================================================================
deploy_infra() {
    log_info "Deploying production infrastructure..."
    
    cd "$PROJECT_ROOT/$TF_DIR"
    
    # Check if state bucket exists
    STATE_BUCKET="fpl-optimizer-terraform-state"
    if ! aws s3 ls "s3://$STATE_BUCKET" &> /dev/null; then
        log_warn "Terraform state bucket doesn't exist. Creating..."
        aws s3 mb "s3://$STATE_BUCKET" --region "$AWS_REGION"
        aws s3api put-bucket-versioning --bucket "$STATE_BUCKET" --versioning-configuration Status=Enabled
        
        # Create DynamoDB lock table
        aws dynamodb create-table \
            --table-name fpl-optimizer-terraform-locks \
            --attribute-definitions AttributeName=LockID,AttributeType=S \
            --key-schema AttributeName=LockID,KeyType=HASH \
            --billing-mode PAY_PER_REQUEST \
            --region "$AWS_REGION" 2>/dev/null || true
    fi
    
    # Initialize Terraform
    log_info "Initializing Terraform..."
    terraform init -upgrade
    
    # Validate
    log_info "Validating Terraform configuration..."
    terraform validate
    
    # Plan
    log_info "Planning infrastructure changes..."
    terraform plan -out=tfplan
    
    # Confirm
    echo ""
    read -p "Apply these changes? (yes/no): " CONFIRM
    if [ "$CONFIRM" != "yes" ]; then
        log_warn "Deployment cancelled"
        exit 0
    fi
    
    # Apply
    log_info "Applying infrastructure changes..."
    terraform apply tfplan
    
    # Cleanup plan file
    rm -f tfplan
    
    cd "$PROJECT_ROOT"
    log_success "Infrastructure deployed"
}

# =============================================================================
# Deploy Lambdas
# =============================================================================
deploy_lambdas() {
    log_info "Deploying Lambda functions..."
    
    ECR_REGISTRY="$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com"
    
    # Login to ECR
    log_info "Logging in to ECR..."
    aws ecr get-login-password --region "$AWS_REGION" | \
        docker login --username AWS --password-stdin "$ECR_REGISTRY"
    
    # Build and push API Lambda
    log_info "Building API Lambda..."
    docker build -t fpl-optimizer-api:latest \
        -f backend/lambdas/api/Dockerfile \
        backend/
    
    docker tag fpl-optimizer-api:latest "$ECR_REGISTRY/fpl-optimizer-api:latest"
    docker tag fpl-optimizer-api:latest "$ECR_REGISTRY/fpl-optimizer-api:$(git rev-parse --short HEAD)"
    
    log_info "Pushing API Lambda..."
    docker push "$ECR_REGISTRY/fpl-optimizer-api:latest"
    docker push "$ECR_REGISTRY/fpl-optimizer-api:$(git rev-parse --short HEAD)"
    
    # Build and push Optimizer Lambda
    log_info "Building Optimizer Lambda..."
    docker build -t fpl-optimizer-optimize:latest \
        -f backend/lambdas/optimize_squad/Dockerfile \
        backend/
    
    docker tag fpl-optimizer-optimize:latest "$ECR_REGISTRY/fpl-optimizer-optimize:latest"
    docker push "$ECR_REGISTRY/fpl-optimizer-optimize:latest"
    
    # Build and push Training container
    log_info "Building Training container..."
    docker build -t fpl-optimizer-training:latest \
        -f deploy/gamma/Dockerfile.training \
        backend/
    
    docker tag fpl-optimizer-training:latest "$ECR_REGISTRY/fpl-optimizer-training:latest"
    docker push "$ECR_REGISTRY/fpl-optimizer-training:latest"
    
    # Update Lambda functions
    log_info "Updating Lambda functions..."
    
    aws lambda update-function-code \
        --function-name fpl-optimizer-prod-api \
        --image-uri "$ECR_REGISTRY/fpl-optimizer-api:latest" \
        --region "$AWS_REGION" 2>/dev/null || log_warn "API Lambda not found (will be created by Terraform)"
    
    aws lambda update-function-code \
        --function-name fpl-optimizer-prod-optimizer \
        --image-uri "$ECR_REGISTRY/fpl-optimizer-optimize:latest" \
        --region "$AWS_REGION" 2>/dev/null || log_warn "Optimizer Lambda not found"
    
    log_success "Lambda functions deployed"
}

# =============================================================================
# Deploy Frontend
# =============================================================================
deploy_frontend() {
    log_info "Deploying frontend..."
    
    # Get bucket name from Terraform output
    cd "$PROJECT_ROOT/$TF_DIR"
    FRONTEND_BUCKET=$(terraform output -raw frontend_bucket 2>/dev/null || echo "")
    CLOUDFRONT_ID=$(terraform output -raw cloudfront_distribution_id 2>/dev/null || echo "")
    cd "$PROJECT_ROOT"
    
    if [ -z "$FRONTEND_BUCKET" ]; then
        log_warn "Frontend bucket not configured in Terraform"
        log_info "Skipping frontend deployment"
        return
    fi
    
    # Check Node.js
    if ! command -v node &> /dev/null; then
        log_error "Node.js is not installed"
        exit 1
    fi
    
    # Build frontend
    log_info "Building frontend..."
    cd frontend/webapp
    npm ci
    
    # Get API URL from Terraform
    cd "$PROJECT_ROOT/$TF_DIR"
    API_URL=$(terraform output -raw api_function_url 2>/dev/null || echo "")
    cd "$PROJECT_ROOT/frontend/webapp"
    
    VITE_ENV=prod \
    VITE_API_BASE_URL="$API_URL" \
    VITE_APP_TITLE="FPL Optimizer" \
    npm run build
    
    cd "$PROJECT_ROOT"
    
    # Upload to S3
    log_info "Uploading to S3..."
    aws s3 sync frontend/webapp/dist "s3://$FRONTEND_BUCKET/" --delete
    
    # Invalidate CloudFront
    if [ -n "$CLOUDFRONT_ID" ]; then
        log_info "Invalidating CloudFront cache..."
        aws cloudfront create-invalidation \
            --distribution-id "$CLOUDFRONT_ID" \
            --paths "/*"
    fi
    
    log_success "Frontend deployed"
}

# =============================================================================
# Full Deployment
# =============================================================================
deploy_all() {
    log_info "Starting full production deployment..."
    echo ""
    
    check_prerequisites
    setup_env
    
    deploy_infra
    deploy_lambdas
    deploy_frontend
    
    echo ""
    log_success "Production deployment complete!"
    show_status
}

# =============================================================================
# Trigger ML Training
# =============================================================================
trigger_training() {
    log_info "Triggering ML training pipeline..."
    
    # Get Step Functions ARN
    cd "$PROJECT_ROOT/$TF_DIR"
    TRAINING_ARN=$(terraform output -raw training_pipeline_arn 2>/dev/null || echo "")
    cd "$PROJECT_ROOT"
    
    if [ -z "$TRAINING_ARN" ]; then
        log_error "Training pipeline ARN not found"
        exit 1
    fi
    
    EXECUTION_NAME="manual-$(date +%Y%m%d-%H%M%S)"
    
    log_info "Starting execution: $EXECUTION_NAME"
    aws stepfunctions start-execution \
        --state-machine-arn "$TRAINING_ARN" \
        --name "$EXECUTION_NAME" \
        --region "$AWS_REGION"
    
    log_success "Training pipeline triggered!"
    echo ""
    echo "Monitor progress:"
    echo "  AWS Console → Step Functions → fpl-optimizer-prod-training-pipeline"
    echo ""
    echo "Or run:"
    echo "  aws stepfunctions describe-execution --execution-arn \$(aws stepfunctions list-executions --state-machine-arn $TRAINING_ARN --max-results 1 --query 'executions[0].executionArn' --output text)"
}

# =============================================================================
# Show Status
# =============================================================================
show_status() {
    log_info "Production deployment status..."
    echo ""
    
    setup_env
    
    echo -e "${CYAN}AWS Account:${NC} $AWS_ACCOUNT_ID"
    echo -e "${CYAN}Region:${NC} $AWS_REGION"
    echo ""
    
    # Lambda status
    echo -e "${CYAN}Lambda Functions:${NC}"
    for func in api optimizer ingest; do
        STATUS=$(aws lambda get-function --function-name "fpl-optimizer-prod-$func" --query 'Configuration.State' --output text 2>/dev/null || echo "Not found")
        if [ "$STATUS" == "Active" ]; then
            echo -e "  fpl-optimizer-prod-$func: ${GREEN}$STATUS${NC}"
        else
            echo -e "  fpl-optimizer-prod-$func: ${YELLOW}$STATUS${NC}"
        fi
    done
    echo ""
    
    # API URL
    cd "$PROJECT_ROOT/$TF_DIR"
    API_URL=$(terraform output -raw api_function_url 2>/dev/null || echo "Not deployed")
    cd "$PROJECT_ROOT"
    
    echo -e "${CYAN}API URL:${NC} $API_URL"
    
    # Health check
    if [ "$API_URL" != "Not deployed" ]; then
        HEALTH=$(curl -s "${API_URL}health" 2>/dev/null | python3 -c "import sys,json; print(json.load(sys.stdin).get('status','unknown'))" 2>/dev/null || echo "unreachable")
        if [ "$HEALTH" == "healthy" ]; then
            echo -e "${CYAN}API Health:${NC} ${GREEN}$HEALTH${NC}"
        else
            echo -e "${CYAN}API Health:${NC} ${RED}$HEALTH${NC}"
        fi
    fi
    echo ""
    
    # Step Functions
    echo -e "${CYAN}Step Functions:${NC}"
    for pipeline in training scoring; do
        ARN=$(aws stepfunctions list-state-machines --query "stateMachines[?contains(name,'$pipeline')].stateMachineArn" --output text 2>/dev/null | head -1)
        if [ -n "$ARN" ]; then
            LAST_STATUS=$(aws stepfunctions list-executions --state-machine-arn "$ARN" --max-results 1 --query 'executions[0].status' --output text 2>/dev/null || echo "No executions")
            echo -e "  $pipeline-pipeline: $LAST_STATUS"
        fi
    done
}

# =============================================================================
# View Logs
# =============================================================================
view_logs() {
    LOG_GROUP=${1:-"/aws/lambda/fpl-optimizer-prod-api"}
    
    log_info "Viewing logs: $LOG_GROUP"
    
    aws logs tail "$LOG_GROUP" --follow --format short
}

# =============================================================================
# Rollback
# =============================================================================
rollback() {
    log_warn "Rollback functionality"
    echo ""
    echo "To rollback to a previous version:"
    echo ""
    echo "1. Lambda functions:"
    echo "   aws lambda update-function-code \\"
    echo "     --function-name fpl-optimizer-prod-api \\"
    echo "     --image-uri <previous-image-uri>"
    echo ""
    echo "2. Infrastructure (Terraform):"
    echo "   cd $TF_DIR"
    echo "   git checkout <previous-commit> -- *.tf"
    echo "   terraform apply"
    echo ""
    echo "3. Full rollback:"
    echo "   git revert HEAD"
    echo "   ./scripts/prod.sh deploy"
}

# =============================================================================
# Main
# =============================================================================
COMMAND=${1:-deploy}

case $COMMAND in
    deploy)
        deploy_all
        ;;
    infra)
        check_prerequisites
        setup_env
        deploy_infra
        ;;
    lambdas)
        check_prerequisites
        setup_env
        deploy_lambdas
        ;;
    frontend)
        check_prerequisites
        setup_env
        deploy_frontend
        ;;
    train)
        setup_env
        trigger_training
        ;;
    status)
        show_status
        ;;
    logs)
        view_logs "$2"
        ;;
    rollback)
        rollback
        ;;
    *)
        echo "Usage: $0 {deploy|infra|lambdas|frontend|train|status|logs|rollback}"
        echo ""
        echo "Commands:"
        echo "  deploy    - Full production deployment"
        echo "  infra     - Deploy infrastructure only"
        echo "  lambdas   - Deploy Lambda functions only"
        echo "  frontend  - Deploy frontend only"
        echo "  train     - Trigger ML training pipeline"
        echo "  status    - Show deployment status"
        echo "  logs      - View CloudWatch logs"
        echo "  rollback  - Rollback instructions"
        exit 1
        ;;
esac

