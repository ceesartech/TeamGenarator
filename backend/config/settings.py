"""
Unified Configuration Settings for FPL Optimizer.

Supports three environments: dev, gamma, prod
Each environment has appropriate defaults and validation.
"""

from enum import Enum
from functools import lru_cache
from typing import Optional, Literal
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings


class Environment(str, Enum):
    """Application environment."""
    DEV = "dev"
    GAMMA = "gamma"  # Pre-production / staging
    PROD = "prod"


class DatabaseConfig(BaseSettings):
    """Database configuration - supports local, managed Postgres, or DynamoDB."""
    
    # Database type: postgres, dynamodb, or local (sqlite for dev)
    db_type: Literal["postgres", "dynamodb", "local"] = Field(
        default="local",
        description="Database type to use"
    )
    
    # PostgreSQL settings (gamma/prod)
    postgres_host: str = Field(default="localhost", description="PostgreSQL host")
    postgres_port: int = Field(default=5432, description="PostgreSQL port")
    postgres_db: str = Field(default="fpl_optimizer", description="Database name")
    postgres_user: str = Field(default="postgres", description="Database user")
    postgres_password: str = Field(default="", description="Database password")
    postgres_ssl_mode: str = Field(default="prefer", description="SSL mode")
    
    # DynamoDB settings (AWS)
    dynamodb_table: str = Field(default="", description="DynamoDB table name")
    dynamodb_endpoint: Optional[str] = Field(
        default=None,
        description="Local DynamoDB endpoint (for dev)"
    )
    
    @property
    def postgres_url(self) -> str:
        """Construct PostgreSQL connection URL."""
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
            f"?sslmode={self.postgres_ssl_mode}"
        )
    
    class Config:
        env_prefix = "DB_"


class StorageConfig(BaseSettings):
    """Storage configuration for S3/compatible object storage."""
    
    # Storage type: s3, minio (for dev), or local filesystem
    storage_type: Literal["s3", "minio", "local"] = Field(
        default="local",
        description="Storage backend type"
    )
    
    # S3/MinIO settings
    raw_bucket: str = Field(default="fpl-raw", description="Bucket for raw data")
    refined_bucket: str = Field(default="fpl-refined", description="Bucket for processed data")
    models_bucket: str = Field(default="fpl-models", description="Bucket for ML models")
    batch_bucket: str = Field(default="fpl-batch", description="Bucket for batch outputs")
    
    # Endpoint override (for MinIO/LocalStack in dev)
    endpoint_url: Optional[str] = Field(
        default=None,
        description="S3-compatible endpoint URL"
    )
    
    # Local storage path (for dev without S3)
    local_storage_path: str = Field(
        default="./data",
        description="Local filesystem path for data storage"
    )
    
    class Config:
        env_prefix = "STORAGE_"


class FPLConfig(BaseSettings):
    """FPL API configuration."""
    
    base_url: str = Field(
        default="https://fantasy.premierleague.com/api",
        description="FPL API base URL"
    )
    
    # Rate limiting (more conservative in prod)
    rate_limit_per_minute: int = Field(
        default=60,
        description="Max requests per minute to FPL API"
    )
    
    # User credentials (optional)
    email: Optional[str] = Field(default=None, description="FPL login email")
    password: Optional[str] = Field(default=None, description="FPL login password")
    team_id: Optional[int] = Field(default=None, description="FPL team ID")
    
    # Request settings
    request_timeout: int = Field(default=30, description="Request timeout in seconds")
    retry_attempts: int = Field(default=3, description="Number of retry attempts")
    
    class Config:
        env_prefix = "FPL_"


class MLConfig(BaseSettings):
    """Machine Learning configuration."""
    
    # Training environment
    training_env: Literal["local", "gamma", "prod"] = Field(
        default="local",
        description="ML training environment"
    )
    
    # Model paths
    xpts_model_path: str = Field(
        default="models/xpts/latest/model.joblib",
        description="Path to xPts model"
    )
    minutes_model_path: str = Field(
        default="models/minutes/latest/model.joblib",
        description="Path to minutes model"
    )
    
    # Training configuration
    training_epochs: int = Field(default=100, description="Number of training epochs")
    early_stopping_rounds: int = Field(default=10, description="Early stopping rounds")
    validation_split: float = Field(default=0.2, description="Validation split ratio")
    
    # Data sampling (for faster dev/gamma runs)
    sample_fraction: float = Field(
        default=1.0,
        description="Fraction of data to use (1.0 = all, 0.1 = 10%)"
    )
    
    # GPU settings
    use_gpu: bool = Field(default=False, description="Use GPU for training")
    gpu_provider: Optional[str] = Field(
        default=None,
        description="GPU provider for gamma (runpod, vastai, etc.)"
    )
    
    # SageMaker settings (prod)
    sagemaker_role: Optional[str] = Field(
        default=None,
        description="SageMaker execution role ARN"
    )
    sagemaker_instance_type: str = Field(
        default="ml.m5.large",
        description="SageMaker training instance type"
    )
    use_spot_instances: bool = Field(
        default=True,
        description="Use spot instances for cost savings"
    )
    
    class Config:
        env_prefix = "ML_"


class APIConfig(BaseSettings):
    """API server configuration."""
    
    host: str = Field(default="0.0.0.0", description="API host")
    port: int = Field(default=8001, description="API port")
    
    # CORS settings
    cors_origins: str = Field(
        default="*",
        description="Comma-separated list of allowed CORS origins"
    )
    
    # Rate limiting
    rate_limit_per_minute: int = Field(
        default=100,
        description="API rate limit per minute per client"
    )
    
    # Request settings
    request_timeout: int = Field(default=30, description="Request timeout")
    max_request_size: int = Field(
        default=10 * 1024 * 1024,  # 10MB
        description="Max request body size"
    )
    
    # Debug mode
    debug: bool = Field(default=False, description="Enable debug mode")
    
    @property
    def cors_origins_list(self) -> list[str]:
        """Parse CORS origins into a list."""
        return [origin.strip() for origin in self.cors_origins.split(",")]
    
    class Config:
        env_prefix = "API_"


class Settings(BaseSettings):
    """
    Main application settings.
    
    Aggregates all configuration subsystems and provides
    environment-aware defaults.
    """
    
    # Core settings
    app_name: str = Field(default="FPL Optimizer", description="Application name")
    app_version: str = Field(default="1.0.0", description="Application version")
    
    # Environment
    env: Environment = Field(
        default=Environment.DEV,
        description="Application environment (dev, gamma, prod)"
    )
    
    # AWS settings
    aws_region: str = Field(default="us-east-1", description="AWS region")
    aws_account_id: Optional[str] = Field(default=None, description="AWS account ID")
    
    # Secrets Manager / SSM prefix
    secrets_prefix: str = Field(
        default="/fpl-optimizer",
        description="Prefix for AWS Secrets Manager / SSM parameters"
    )
    
    # Logging
    log_level: str = Field(default="INFO", description="Logging level")
    log_format: Literal["json", "text"] = Field(
        default="text",
        description="Log format (json for prod, text for dev)"
    )
    
    # Default optimization settings
    default_budget: float = Field(default=100.0, description="Default budget")
    default_horizon: int = Field(default=6, description="Default optimization horizon")
    default_discount: float = Field(default=0.92, description="Default discount factor")
    
    # Backwards compatibility aliases
    debug: bool = Field(default=False, description="Debug mode (alias for api.debug)")
    
    # Sub-configurations
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)
    fpl: FPLConfig = Field(default_factory=FPLConfig)
    ml: MLConfig = Field(default_factory=MLConfig)
    api: APIConfig = Field(default_factory=APIConfig)
    
    @model_validator(mode="after")
    def set_environment_defaults(self) -> "Settings":
        """Apply environment-specific defaults after loading."""
        if self.env == Environment.DEV:
            self._apply_dev_defaults()
        elif self.env == Environment.GAMMA:
            self._apply_gamma_defaults()
        elif self.env == Environment.PROD:
            self._apply_prod_defaults()
        return self
    
    def _apply_dev_defaults(self) -> None:
        """Apply development environment defaults."""
        self.api.debug = True
        self.log_format = "text"
        self.database.db_type = "local"
        self.storage.storage_type = "local"
        self.ml.training_env = "local"
        self.ml.sample_fraction = 0.1  # Use 10% of data for faster dev
        self.fpl.rate_limit_per_minute = 120  # More lenient for dev
    
    def _apply_gamma_defaults(self) -> None:
        """Apply gamma (pre-production) environment defaults."""
        self.log_format = "json"
        self.database.db_type = "postgres"
        self.storage.storage_type = "s3"  # Or compatible object storage
        self.ml.training_env = "gamma"
        self.ml.sample_fraction = 0.5  # Use 50% of data for gamma
        self.ml.training_epochs = 50  # Fewer epochs for cost savings
        self.fpl.rate_limit_per_minute = 30  # More conservative
    
    def _apply_prod_defaults(self) -> None:
        """Apply production environment defaults."""
        self.api.debug = False
        self.log_format = "json"
        self.database.db_type = "dynamodb"
        self.storage.storage_type = "s3"
        self.ml.training_env = "prod"
        self.ml.sample_fraction = 1.0  # Use all data
        self.ml.use_spot_instances = True
        self.fpl.rate_limit_per_minute = 20  # Most conservative
    
    @property
    def is_dev(self) -> bool:
        return self.env == Environment.DEV
    
    @property
    def is_gamma(self) -> bool:
        return self.env == Environment.GAMMA
    
    @property
    def is_prod(self) -> bool:
        return self.env == Environment.PROD
    
    @property
    def environment(self) -> str:
        """Alias for env.value for backwards compatibility."""
        return self.env.value
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"  # Ignore unknown environment variables


@lru_cache()
def get_settings() -> Settings:
    """
    Get cached settings instance.
    
    Uses LRU cache to avoid re-reading environment variables
    on every call.
    """
    return Settings()


def reload_settings() -> Settings:
    """
    Force reload settings (clears cache).
    
    Useful for testing or when environment variables change.
    """
    get_settings.cache_clear()
    return get_settings()

