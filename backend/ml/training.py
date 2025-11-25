"""
Environment-aware ML Training for FPL Optimizer.

Supports three training environments:
- local: Fast development training with sampled data
- gamma: Pre-production training with moderate data
- prod: Full production training with all data
"""

import os
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Literal, Dict, Any
from datetime import datetime

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class TrainingConfig:
    """Configuration for ML training based on environment."""
    
    # Environment
    env: Literal["local", "gamma", "prod"] = "local"
    
    # Data settings
    sample_fraction: float = 1.0
    train_split: float = 0.8
    validation_split: float = 0.1
    
    # Model settings
    model_type: str = "xgboost"
    
    # Training hyperparameters
    epochs: int = 100
    early_stopping_rounds: int = 10
    learning_rate: float = 0.1
    max_depth: int = 6
    n_estimators: int = 100
    
    # GPU settings
    use_gpu: bool = False
    
    # Output settings
    output_dir: str = "./models"
    model_name: str = "xpts"
    
    # Storage settings (for remote storage)
    storage_type: Literal["local", "s3"] = "local"
    s3_bucket: Optional[str] = None
    
    @classmethod
    def for_environment(cls, env: str) -> "TrainingConfig":
        """Create config with environment-specific defaults."""
        configs = {
            "local": cls(
                env="local",
                sample_fraction=0.1,  # Use 10% of data
                epochs=50,
                early_stopping_rounds=5,
                n_estimators=50,
                storage_type="local",
            ),
            "gamma": cls(
                env="gamma",
                sample_fraction=0.5,  # Use 50% of data
                epochs=50,
                early_stopping_rounds=10,
                n_estimators=100,
                storage_type="local",  # Or "s3" if configured
            ),
            "prod": cls(
                env="prod",
                sample_fraction=1.0,  # Use all data
                epochs=100,
                early_stopping_rounds=10,
                n_estimators=200,
                use_gpu=True,
                storage_type="s3",
            ),
        }
        return configs.get(env, configs["local"])
    
    @classmethod
    def from_env(cls) -> "TrainingConfig":
        """Load config from environment variables."""
        env = os.getenv("ML_TRAINING_ENV", "local")
        config = cls.for_environment(env)
        
        # Override with specific env vars if set
        if os.getenv("ML_SAMPLE_FRACTION"):
            config.sample_fraction = float(os.getenv("ML_SAMPLE_FRACTION"))
        if os.getenv("ML_TRAINING_EPOCHS"):
            config.epochs = int(os.getenv("ML_TRAINING_EPOCHS"))
        if os.getenv("ML_EARLY_STOPPING_ROUNDS"):
            config.early_stopping_rounds = int(os.getenv("ML_EARLY_STOPPING_ROUNDS"))
        if os.getenv("ML_USE_GPU"):
            config.use_gpu = os.getenv("ML_USE_GPU", "").lower() == "true"
        if os.getenv("STORAGE_TYPE"):
            config.storage_type = os.getenv("STORAGE_TYPE")
        if os.getenv("STORAGE_MODELS_BUCKET"):
            config.s3_bucket = os.getenv("STORAGE_MODELS_BUCKET")
        
        return config


class MLTrainer:
    """
    Environment-aware ML trainer for FPL predictions.
    
    Usage:
        config = TrainingConfig.for_environment("gamma")
        trainer = MLTrainer(config)
        metrics = trainer.train(data)
        trainer.save_model()
    """
    
    def __init__(self, config: TrainingConfig):
        self.config = config
        self.model = None
        self.metrics: Dict[str, Any] = {}
        self.feature_names: list = []
        
        logger.info(f"Initialized MLTrainer for {config.env} environment")
        logger.info(f"  Sample fraction: {config.sample_fraction}")
        logger.info(f"  Epochs: {config.epochs}")
        logger.info(f"  Use GPU: {config.use_gpu}")
    
    def load_data(self, data_path: str) -> pd.DataFrame:
        """
        Load and sample data based on config.
        
        Args:
            data_path: Path to parquet/csv file or S3 URI
        
        Returns:
            DataFrame with training data
        """
        logger.info(f"Loading data from {data_path}")
        
        # Load data
        if data_path.endswith(".parquet"):
            df = pd.read_parquet(data_path)
        elif data_path.endswith(".csv"):
            df = pd.read_csv(data_path)
        else:
            raise ValueError(f"Unsupported file format: {data_path}")
        
        original_size = len(df)
        
        # Sample data if not using full dataset
        if self.config.sample_fraction < 1.0:
            df = df.sample(frac=self.config.sample_fraction, random_state=42)
            logger.info(f"Sampled {len(df)}/{original_size} rows ({self.config.sample_fraction*100:.0f}%)")
        
        return df
    
    def prepare_features(self, df: pd.DataFrame, target_col: str = "total_points") -> tuple:
        """
        Prepare features and target for training.
        
        Returns:
            (X_train, X_val, X_test, y_train, y_val, y_test)
        """
        from sklearn.model_selection import train_test_split
        
        # Identify feature columns (exclude target and metadata)
        exclude_cols = [
            target_col, "player_id", "gameweek", "season", "name", "web_name",
            "team_id", "element_type", "id"
        ]
        feature_cols = [c for c in df.columns if c not in exclude_cols and df[c].dtype in ["int64", "float64"]]
        self.feature_names = feature_cols
        
        X = df[feature_cols].fillna(0)
        y = df[target_col].fillna(0)
        
        # Time-based split (if gameweek column exists)
        if "gameweek" in df.columns:
            df_sorted = df.sort_values("gameweek")
            train_size = int(len(df_sorted) * self.config.train_split)
            val_size = int(len(df_sorted) * self.config.validation_split)
            
            X_train = X.iloc[:train_size]
            y_train = y.iloc[:train_size]
            X_val = X.iloc[train_size:train_size + val_size]
            y_val = y.iloc[train_size:train_size + val_size]
            X_test = X.iloc[train_size + val_size:]
            y_test = y.iloc[train_size + val_size:]
        else:
            # Random split
            X_train, X_temp, y_train, y_temp = train_test_split(
                X, y, train_size=self.config.train_split, random_state=42
            )
            X_val, X_test, y_val, y_test = train_test_split(
                X_temp, y_temp, train_size=0.5, random_state=42
            )
        
        logger.info(f"Data split: train={len(X_train)}, val={len(X_val)}, test={len(X_test)}")
        
        return X_train, X_val, X_test, y_train, y_val, y_test
    
    def train(self, X_train, y_train, X_val, y_val) -> Dict[str, float]:
        """
        Train the model with environment-appropriate settings.
        
        Returns:
            Dictionary of training metrics
        """
        logger.info(f"Training {self.config.model_type} model...")
        
        if self.config.model_type == "xgboost":
            self._train_xgboost(X_train, y_train, X_val, y_val)
        elif self.config.model_type == "lightgbm":
            self._train_lightgbm(X_train, y_train, X_val, y_val)
        else:
            self._train_sklearn(X_train, y_train, X_val, y_val)
        
        return self.metrics
    
    def _train_xgboost(self, X_train, y_train, X_val, y_val):
        """Train XGBoost model."""
        try:
            import xgboost as xgb
        except ImportError:
            logger.warning("XGBoost not installed, falling back to sklearn")
            return self._train_sklearn(X_train, y_train, X_val, y_val)
        
        # Configure GPU if available and enabled
        tree_method = "hist"
        device = "cpu"
        if self.config.use_gpu:
            try:
                device = "cuda"
                tree_method = "gpu_hist"
            except Exception:
                logger.warning("GPU not available, using CPU")
        
        params = {
            "objective": "reg:squarederror",
            "learning_rate": self.config.learning_rate,
            "max_depth": self.config.max_depth,
            "n_estimators": self.config.n_estimators,
            "tree_method": tree_method,
            "device": device,
            "early_stopping_rounds": self.config.early_stopping_rounds,
            "random_state": 42,
        }
        
        self.model = xgb.XGBRegressor(**params)
        self.model.fit(
            X_train, y_train,
            eval_set=[(X_val, y_val)],
            verbose=self.config.epochs // 10 if self.config.epochs > 10 else 1
        )
        
        # Calculate metrics
        train_pred = self.model.predict(X_train)
        val_pred = self.model.predict(X_val)
        
        self.metrics = {
            "train_rmse": np.sqrt(np.mean((y_train - train_pred) ** 2)),
            "val_rmse": np.sqrt(np.mean((y_val - val_pred) ** 2)),
            "train_mae": np.mean(np.abs(y_train - train_pred)),
            "val_mae": np.mean(np.abs(y_val - val_pred)),
            "best_iteration": self.model.best_iteration if hasattr(self.model, "best_iteration") else self.config.n_estimators,
        }
        
        logger.info(f"Training metrics: {self.metrics}")
    
    def _train_lightgbm(self, X_train, y_train, X_val, y_val):
        """Train LightGBM model."""
        try:
            import lightgbm as lgb
        except ImportError:
            logger.warning("LightGBM not installed, falling back to sklearn")
            return self._train_sklearn(X_train, y_train, X_val, y_val)
        
        params = {
            "objective": "regression",
            "learning_rate": self.config.learning_rate,
            "max_depth": self.config.max_depth,
            "n_estimators": self.config.n_estimators,
            "device": "gpu" if self.config.use_gpu else "cpu",
            "random_state": 42,
        }
        
        self.model = lgb.LGBMRegressor(**params)
        self.model.fit(
            X_train, y_train,
            eval_set=[(X_val, y_val)],
            callbacks=[lgb.early_stopping(self.config.early_stopping_rounds)]
        )
        
        # Calculate metrics
        train_pred = self.model.predict(X_train)
        val_pred = self.model.predict(X_val)
        
        self.metrics = {
            "train_rmse": np.sqrt(np.mean((y_train - train_pred) ** 2)),
            "val_rmse": np.sqrt(np.mean((y_val - val_pred) ** 2)),
            "train_mae": np.mean(np.abs(y_train - train_pred)),
            "val_mae": np.mean(np.abs(y_val - val_pred)),
        }
    
    def _train_sklearn(self, X_train, y_train, X_val, y_val):
        """Train sklearn GradientBoosting model (fallback)."""
        from sklearn.ensemble import GradientBoostingRegressor
        
        self.model = GradientBoostingRegressor(
            learning_rate=self.config.learning_rate,
            max_depth=self.config.max_depth,
            n_estimators=self.config.n_estimators,
            random_state=42,
        )
        self.model.fit(X_train, y_train)
        
        # Calculate metrics
        train_pred = self.model.predict(X_train)
        val_pred = self.model.predict(X_val)
        
        self.metrics = {
            "train_rmse": np.sqrt(np.mean((y_train - train_pred) ** 2)),
            "val_rmse": np.sqrt(np.mean((y_val - val_pred) ** 2)),
            "train_mae": np.mean(np.abs(y_train - train_pred)),
            "val_mae": np.mean(np.abs(y_val - val_pred)),
        }
    
    def evaluate(self, X_test, y_test) -> Dict[str, float]:
        """Evaluate model on test set."""
        if self.model is None:
            raise ValueError("Model not trained yet")
        
        predictions = self.model.predict(X_test)
        
        test_metrics = {
            "test_rmse": np.sqrt(np.mean((y_test - predictions) ** 2)),
            "test_mae": np.mean(np.abs(y_test - predictions)),
            "test_r2": 1 - (np.sum((y_test - predictions) ** 2) / np.sum((y_test - np.mean(y_test)) ** 2)),
        }
        
        self.metrics.update(test_metrics)
        logger.info(f"Test metrics: {test_metrics}")
        
        return test_metrics
    
    def save_model(self, version: Optional[str] = None) -> str:
        """
        Save model to local or S3.
        
        Returns:
            Path to saved model
        """
        import joblib
        
        if self.model is None:
            raise ValueError("Model not trained yet")
        
        version = version or datetime.now().strftime("%Y%m%d_%H%M%S")
        model_dir = Path(self.config.output_dir) / self.config.model_name / version
        model_dir.mkdir(parents=True, exist_ok=True)
        
        # Save model
        model_path = model_dir / "model.joblib"
        joblib.dump(self.model, model_path)
        
        # Save metadata
        metadata = {
            "version": version,
            "env": self.config.env,
            "model_type": self.config.model_type,
            "metrics": self.metrics,
            "feature_names": self.feature_names,
            "config": {
                "sample_fraction": self.config.sample_fraction,
                "epochs": self.config.epochs,
                "learning_rate": self.config.learning_rate,
                "max_depth": self.config.max_depth,
                "n_estimators": self.config.n_estimators,
            },
            "trained_at": datetime.now().isoformat(),
        }
        
        import json
        with open(model_dir / "metadata.json", "w") as f:
            json.dump(metadata, f, indent=2)
        
        logger.info(f"Model saved to {model_path}")
        
        # Upload to S3 if configured
        if self.config.storage_type == "s3" and self.config.s3_bucket:
            self._upload_to_s3(model_dir, version)
        
        # Update "latest" symlink
        latest_path = Path(self.config.output_dir) / self.config.model_name / "latest"
        if latest_path.exists() or latest_path.is_symlink():
            latest_path.unlink()
        latest_path.symlink_to(version)
        
        return str(model_path)
    
    def _upload_to_s3(self, model_dir: Path, version: str):
        """Upload model to S3."""
        try:
            import boto3
            
            s3 = boto3.client("s3")
            bucket = self.config.s3_bucket
            prefix = f"{self.config.model_name}/{version}"
            
            for file_path in model_dir.glob("*"):
                if file_path.is_file():
                    key = f"{prefix}/{file_path.name}"
                    s3.upload_file(str(file_path), bucket, key)
                    logger.info(f"Uploaded {file_path} to s3://{bucket}/{key}")
            
            # Also upload as "latest"
            latest_prefix = f"{self.config.model_name}/latest"
            for file_path in model_dir.glob("*"):
                if file_path.is_file():
                    key = f"{latest_prefix}/{file_path.name}"
                    s3.upload_file(str(file_path), bucket, key)
            
        except Exception as e:
            logger.error(f"Failed to upload to S3: {e}")


def train_xpts_model(
    data_path: Optional[str] = None,
    output_dir: str = "./models",
    env: str = "local",
    fetch_data: bool = True,
) -> str:
    """
    Complete training workflow for xPts model.
    
    Args:
        data_path: Path to existing training data (optional)
        output_dir: Directory to save model
        env: Training environment (local, gamma, prod)
        fetch_data: If True and no data_path, fetch from FPL API
    
    Returns:
        Path to saved model
    """
    import asyncio
    from pathlib import Path
    
    logger.info(f"Starting xPts model training (env={env})")
    
    # Get or fetch training data
    if data_path and Path(data_path).exists():
        logger.info(f"Using existing data: {data_path}")
    elif fetch_data:
        logger.info("Fetching training data from FPL API...")
        from .data_pipeline import fetch_training_data
        
        data_dir = Path(output_dir).parent / "data"
        asyncio.run(fetch_training_data(str(data_dir)))
        data_path = str(data_dir / "features.parquet")
        logger.info(f"Fetched data saved to {data_path}")
    else:
        raise ValueError("No data path provided and fetch_data=False")
    
    # Build config
    config = TrainingConfig.for_environment(env)
    config.output_dir = output_dir
    config.model_name = "xpts"
    
    # Train
    trainer = MLTrainer(config)
    df = trainer.load_data(data_path)
    
    # Use ep_next as target (FPL's expected points for validation)
    if "ep_next" in df.columns:
        target_col = "ep_next"
    elif "total_points" in df.columns:
        target_col = "total_points"
    else:
        target_col = "points_per_game"
    
    logger.info(f"Training with target column: {target_col}")
    
    X_train, X_val, X_test, y_train, y_val, y_test = trainer.prepare_features(df, target_col)
    trainer.train(X_train, y_train, X_val, y_val)
    trainer.evaluate(X_test, y_test)
    model_path = trainer.save_model()
    
    logger.info(f"Training complete! Model saved to {model_path}")
    logger.info(f"Metrics: {trainer.metrics}")
    
    return model_path


def ensure_models_exist(
    models_dir: str = "./models",
    env: str = "local",
) -> bool:
    """
    Ensure trained models exist, training if necessary.
    
    Returns True if models are available.
    """
    from pathlib import Path
    
    models_path = Path(models_dir)
    xpts_model = models_path / "xpts" / "latest" / "model.joblib"
    
    if xpts_model.exists():
        logger.info(f"Found existing model: {xpts_model}")
        return True
    
    logger.info("No trained models found, training now...")
    
    try:
        train_xpts_model(
            output_dir=models_dir,
            env=env,
            fetch_data=True,
        )
        return True
    except Exception as e:
        logger.error(f"Training failed: {e}")
        return False


def main():
    """CLI entry point for training."""
    import argparse
    
    parser = argparse.ArgumentParser(description="FPL ML Training")
    parser.add_argument("--env", choices=["local", "gamma", "prod"], default="local")
    parser.add_argument("--data", help="Path to training data (optional, will fetch if not provided)")
    parser.add_argument("--output-dir", default="./models")
    parser.add_argument("--sample-fraction", type=float)
    parser.add_argument("--epochs", type=int)
    parser.add_argument("--model-name", default="xpts")
    parser.add_argument("--fetch-data", action="store_true", help="Fetch fresh data from FPL API")
    args = parser.parse_args()
    
    # If no data path and fetch-data, run the complete workflow
    if not args.data or args.fetch_data:
        model_path = train_xpts_model(
            data_path=args.data,
            output_dir=args.output_dir,
            env=args.env,
            fetch_data=True,
        )
        print(f"Model saved to: {model_path}")
        return
    
    # Otherwise, use the provided data
    config = TrainingConfig.for_environment(args.env)
    config.output_dir = args.output_dir
    config.model_name = args.model_name
    
    if args.sample_fraction:
        config.sample_fraction = args.sample_fraction
    if args.epochs:
        config.epochs = args.epochs
    
    trainer = MLTrainer(config)
    df = trainer.load_data(args.data)
    X_train, X_val, X_test, y_train, y_val, y_test = trainer.prepare_features(df)
    trainer.train(X_train, y_train, X_val, y_val)
    trainer.evaluate(X_test, y_test)
    trainer.save_model()
    
    print(f"Training complete! Metrics: {trainer.metrics}")


if __name__ == "__main__":
    main()

