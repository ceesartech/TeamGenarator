"""
Application configuration using Pydantic Settings.
Loads from environment variables with sensible defaults.
"""

from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional
from functools import lru_cache


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # App metadata
    app_name: str = Field(default="FPL Optimizer API", description="Application name")
    app_version: str = Field(default="1.0.0", description="Application version")
    environment: str = Field(default="development", description="Environment name")
    debug: bool = Field(default=False, description="Debug mode")
    
    # AWS Resources
    aws_region: str = Field(default="us-east-1", description="AWS region")
    ddb_table: str = Field(default="", description="DynamoDB table for squads", alias="DDB_TABLE")
    raw_bucket: str = Field(default="", description="S3 bucket for raw data", alias="RAW_BUCKET")
    refined_bucket: str = Field(default="", description="S3 bucket for refined data", alias="REFINED_BUCKET")
    models_bucket: str = Field(default="", description="S3 bucket for ML models", alias="MODELS_BUCKET")
    
    # FPL API Configuration
    fpl_base_url: str = Field(
        default="https://fantasy.premierleague.com/api",
        description="FPL API base URL"
    )
    fpl_base_url_param: str = Field(
        default="/fpl-optimizer/fpl_base_url",
        description="SSM parameter for FPL base URL",
        alias="FPL_BASE_URL_PARAM"
    )
    
    # FPL User Credentials (optional, for account operations)
    fpl_email: Optional[str] = Field(default=None, description="FPL login email", alias="FPL_EMAIL")
    fpl_password: Optional[str] = Field(default=None, description="FPL login password", alias="FPL_PASSWORD")
    fpl_team_id: Optional[int] = Field(default=None, description="FPL team ID", alias="FPL_TEAM_ID")
    
    # Optimization defaults
    default_budget: float = Field(default=100.0, description="Default budget for optimization")
    default_horizon: int = Field(default=6, description="Default horizon for multi-week optimization")
    default_discount: float = Field(default=0.92, description="Default discount factor")
    
    # Model configuration
    xpts_model_path: str = Field(
        default="models/xpts/latest/model.joblib",
        description="Path to xPts model in S3"
    )
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()

