"""
ML Model Registry and Inference for FPL Optimizer.

Provides environment-aware model loading and prediction.
"""

import os
import json
import logging
from pathlib import Path
from typing import Optional, Dict, Any, List
from dataclasses import dataclass

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class ModelInfo:
    """Information about a loaded model."""
    name: str
    version: str
    path: str
    metrics: Dict[str, float]
    feature_names: List[str]
    trained_at: str
    env: str


class ModelRegistry:
    """
    Environment-aware model registry.
    
    Loads models from local filesystem or S3 based on configuration.
    """
    
    def __init__(
        self,
        storage_type: str = "local",
        local_path: str = "./models",
        s3_bucket: Optional[str] = None,
        s3_prefix: str = "",
    ):
        self.storage_type = storage_type
        self.local_path = Path(local_path)
        self.s3_bucket = s3_bucket
        self.s3_prefix = s3_prefix
        self._models: Dict[str, Any] = {}
        self._model_info: Dict[str, ModelInfo] = {}
        
        logger.info(f"ModelRegistry initialized: storage_type={storage_type}")
    
    @classmethod
    def from_env(cls) -> "ModelRegistry":
        """Create registry from environment variables."""
        storage_type = os.getenv("STORAGE_TYPE", "local")
        local_path = os.getenv("ML_MODELS_PATH", "./models")
        s3_bucket = os.getenv("STORAGE_MODELS_BUCKET")
        s3_prefix = os.getenv("ML_MODELS_PREFIX", "")
        
        return cls(
            storage_type=storage_type,
            local_path=local_path,
            s3_bucket=s3_bucket,
            s3_prefix=s3_prefix,
        )
    
    def load_model(
        self,
        model_name: str,
        version: str = "latest",
        force_reload: bool = False,
    ) -> Any:
        """
        Load a model by name and version.
        
        Args:
            model_name: Name of the model (e.g., "xpts", "minutes")
            version: Version string or "latest"
            force_reload: Force reload even if cached
        
        Returns:
            Loaded model object
        """
        cache_key = f"{model_name}:{version}"
        
        if not force_reload and cache_key in self._models:
            logger.debug(f"Using cached model: {cache_key}")
            return self._models[cache_key]
        
        if self.storage_type == "s3":
            model, info = self._load_from_s3(model_name, version)
        else:
            model, info = self._load_from_local(model_name, version)
        
        self._models[cache_key] = model
        self._model_info[cache_key] = info
        
        logger.info(f"Loaded model: {model_name} v{info.version}")
        return model
    
    def _load_from_local(self, model_name: str, version: str) -> tuple:
        """Load model from local filesystem."""
        import joblib
        
        model_dir = self.local_path / model_name / version
        
        if not model_dir.exists():
            raise FileNotFoundError(f"Model not found: {model_dir}")
        
        model_path = model_dir / "model.joblib"
        if not model_path.exists():
            raise FileNotFoundError(f"Model file not found: {model_path}")
        
        model = joblib.load(model_path)
        
        # Load metadata
        metadata_path = model_dir / "metadata.json"
        if metadata_path.exists():
            with open(metadata_path) as f:
                metadata = json.load(f)
        else:
            metadata = {}
        
        info = ModelInfo(
            name=model_name,
            version=metadata.get("version", version),
            path=str(model_path),
            metrics=metadata.get("metrics", {}),
            feature_names=metadata.get("feature_names", []),
            trained_at=metadata.get("trained_at", "unknown"),
            env=metadata.get("env", "unknown"),
        )
        
        return model, info
    
    def _load_from_s3(self, model_name: str, version: str) -> tuple:
        """Load model from S3."""
        import boto3
        import joblib
        import tempfile
        
        if not self.s3_bucket:
            raise ValueError("S3 bucket not configured")
        
        s3 = boto3.client("s3")
        prefix = f"{self.s3_prefix}/{model_name}/{version}".lstrip("/")
        
        # Download model file
        with tempfile.NamedTemporaryFile(delete=False, suffix=".joblib") as f:
            model_key = f"{prefix}/model.joblib"
            try:
                s3.download_fileobj(self.s3_bucket, model_key, f)
            except Exception as e:
                raise FileNotFoundError(f"Model not found in S3: s3://{self.s3_bucket}/{model_key}") from e
            temp_path = f.name
        
        model = joblib.load(temp_path)
        os.unlink(temp_path)
        
        # Try to load metadata
        metadata = {}
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".json") as f:
                metadata_key = f"{prefix}/metadata.json"
                s3.download_fileobj(self.s3_bucket, metadata_key, f)
                f.seek(0)
                metadata = json.load(f)
            os.unlink(f.name)
        except Exception:
            pass
        
        info = ModelInfo(
            name=model_name,
            version=metadata.get("version", version),
            path=f"s3://{self.s3_bucket}/{prefix}/model.joblib",
            metrics=metadata.get("metrics", {}),
            feature_names=metadata.get("feature_names", []),
            trained_at=metadata.get("trained_at", "unknown"),
            env=metadata.get("env", "unknown"),
        )
        
        return model, info
    
    def get_model_info(self, model_name: str, version: str = "latest") -> Optional[ModelInfo]:
        """Get info about a loaded model."""
        cache_key = f"{model_name}:{version}"
        return self._model_info.get(cache_key)
    
    def list_models(self) -> List[str]:
        """List all available model names."""
        if self.storage_type == "s3":
            return self._list_s3_models()
        return self._list_local_models()
    
    def _list_local_models(self) -> List[str]:
        """List models in local storage."""
        if not self.local_path.exists():
            return []
        return [d.name for d in self.local_path.iterdir() if d.is_dir()]
    
    def _list_s3_models(self) -> List[str]:
        """List models in S3."""
        import boto3
        
        if not self.s3_bucket:
            return []
        
        s3 = boto3.client("s3")
        prefix = self.s3_prefix.lstrip("/") + "/"
        
        try:
            response = s3.list_objects_v2(
                Bucket=self.s3_bucket,
                Prefix=prefix,
                Delimiter="/",
            )
            return [p["Prefix"].rstrip("/").split("/")[-1] for p in response.get("CommonPrefixes", [])]
        except Exception as e:
            logger.error(f"Failed to list S3 models: {e}")
            return []


class ExpectedPointsPredictor:
    """
    Predictor for expected points (xPts).
    
    Uses the model registry to load and cache the xPts model.
    """
    
    def __init__(self, registry: Optional[ModelRegistry] = None):
        self.registry = registry or ModelRegistry.from_env()
        self._model = None
        self._feature_names: List[str] = []
    
    def load(self, version: str = "latest"):
        """Load the xPts model."""
        self._model = self.registry.load_model("xpts", version)
        info = self.registry.get_model_info("xpts", version)
        if info:
            self._feature_names = info.feature_names
            logger.info(f"Loaded xPts model v{info.version}, trained on {info.env}")
    
    def predict(self, features: pd.DataFrame) -> np.ndarray:
        """
        Predict expected points for given features.
        
        Args:
            features: DataFrame with feature columns
        
        Returns:
            Array of predicted xPts
        """
        if self._model is None:
            self.load()
        
        # Ensure feature columns match
        if self._feature_names:
            missing = set(self._feature_names) - set(features.columns)
            if missing:
                logger.warning(f"Missing features: {missing}")
                for col in missing:
                    features[col] = 0
            features = features[self._feature_names]
        
        return self._model.predict(features)
    
    def predict_for_players(
        self,
        player_data: List[Dict[str, Any]],
        gameweek: int,
    ) -> Dict[int, float]:
        """
        Predict xPts for a list of players.
        
        Args:
            player_data: List of player dictionaries with features
            gameweek: Target gameweek
        
        Returns:
            Dict mapping player_id to predicted xPts
        """
        if not player_data:
            return {}
        
        df = pd.DataFrame(player_data)
        df["gameweek"] = gameweek
        
        # Build features
        feature_df = self._build_features(df)
        
        # Predict
        predictions = self.predict(feature_df)
        
        return dict(zip(df["player_id"], predictions))
    
    def _build_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Build feature DataFrame from raw player data."""
        # This would include feature engineering logic
        # For now, use columns directly if they exist
        
        numeric_cols = [c for c in df.columns if df[c].dtype in ["int64", "float64"]]
        exclude = ["player_id", "id", "team_id"]
        feature_cols = [c for c in numeric_cols if c not in exclude]
        
        return df[feature_cols].fillna(0)

