"""
Expected Points (xPts) Service - Handles ML model loading and inference.

This service manages the lifecycle of ML models and provides predictions
for expected points for upcoming gameweeks.
"""

import io
import os
import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass
import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)


@dataclass
class PlayerPrediction:
    """Prediction for a single player."""
    player_id: int
    name: str
    position: str
    club_id: int
    price: float
    expected_points: float
    expected_minutes: Optional[float] = None
    ep_by_week: Optional[Dict[int, float]] = None
    confidence: Optional[float] = None


class ModelLoadError(Exception):
    """Error loading ML model."""
    pass


class InferenceError(Exception):
    """Error during inference."""
    pass


class ExpectedPointsService:
    """
    Service for loading ML models and generating expected points predictions.
    
    Supports both local and S3-based model storage, and handles model
    versioning through a simple "latest" convention.
    
    Model loading priority:
    1. Local model path (if provided and exists)
    2. Default local paths (./models/xpts/latest/, ./backend/models/xpts/latest/)
    3. S3 bucket (if configured)
    4. Auto-train if no model found
    """
    
    # Default local model paths to check
    DEFAULT_MODEL_PATHS = [
        "./models/xpts/latest/model.joblib",
        "./backend/models/xpts/latest/model.joblib",
        "../models/xpts/latest/model.joblib",
        "../../models/xpts/latest/model.joblib",
    ]
    
    def __init__(
        self,
        models_bucket: Optional[str] = None,
        models_prefix: str = "models/xpts/latest/",
        local_model_path: Optional[str] = None,
        auto_train: bool = True,
    ):
        """
        Initialize the ExpectedPointsService.
        
        Args:
            models_bucket: S3 bucket containing models (optional)
            models_prefix: S3 prefix for xPts model
            local_model_path: Local path to model file (for development)
            auto_train: If True, automatically train if no model found
        """
        self.models_bucket = models_bucket
        self.models_prefix = models_prefix
        self.local_model_path = local_model_path
        self.auto_train = auto_train
        self._model = None
        self._feature_names: Optional[List[str]] = None
        self._s3_client = None
        self._loaded = False
    
    @property
    def s3_client(self):
        if self._s3_client is None:
            self._s3_client = boto3.client("s3")
        return self._s3_client
    
    def is_loaded(self) -> bool:
        """Check if model is loaded."""
        return self._loaded and self._model is not None
    
    def _find_local_model(self) -> Optional[str]:
        """Find a local model file from default paths."""
        # Check explicit path first
        if self.local_model_path and os.path.exists(self.local_model_path):
            return self.local_model_path
        
        # Check default paths
        for path in self.DEFAULT_MODEL_PATHS:
            if os.path.exists(path):
                logger.info(f"Found model at default path: {path}")
                return path
        
        return None
    
    def _train_model(self) -> bool:
        """Train a new model if auto_train is enabled."""
        if not self.auto_train:
            return False
        
        logger.info("Auto-training xPts model...")
        
        try:
            # Import training module
            import sys
            sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
            
            from ml.training import train_xpts_model
            
            # Determine output directory
            models_dir = "./models"
            for parent_path in ["./backend/models", "../models", "../../models"]:
                parent = os.path.dirname(parent_path)
                if os.path.exists(parent):
                    models_dir = parent_path
                    break
            
            model_path = train_xpts_model(
                output_dir=models_dir,
                env="local",
                fetch_data=True,
            )
            
            logger.info(f"Auto-trained model saved to: {model_path}")
            self.local_model_path = model_path
            return True
            
        except Exception as e:
            logger.error(f"Auto-training failed: {e}")
            return False
    
    def load_model(self, force_reload: bool = False) -> bool:
        """
        Load the xPts model from local path, S3, or train if needed.
        
        Args:
            force_reload: If True, reload even if already loaded
        
        Returns:
            True if model was loaded successfully
        """
        if self._loaded and not force_reload:
            return True
        
        try:
            import joblib
            
            # Try to find local model
            local_path = self._find_local_model()
            
            if local_path:
                logger.info(f"Loading model from local path: {local_path}")
                self._model = joblib.load(local_path)
                self._loaded = True
                
                # Try to load metadata
                metadata_path = os.path.join(os.path.dirname(local_path), "metadata.json")
                if os.path.exists(metadata_path):
                    import json
                    with open(metadata_path) as f:
                        metadata = json.load(f)
                        self._feature_names = metadata.get("feature_names", [])
                        logger.info(f"Loaded model metadata: {metadata.get('metrics', {})}")
                
                return True
            
            # Try S3
            if self.models_bucket:
                model_key = f"{self.models_prefix}model.joblib"
                logger.info(f"Loading model from S3: s3://{self.models_bucket}/{model_key}")
                
                try:
                    response = self.s3_client.get_object(
                        Bucket=self.models_bucket,
                        Key=model_key
                    )
                    model_bytes = response["Body"].read()
                    self._model = joblib.load(io.BytesIO(model_bytes))
                    self._loaded = True
                    
                    # Try to load feature names if available
                    try:
                        features_key = f"{self.models_prefix}metadata.json"
                        features_response = self.s3_client.get_object(
                            Bucket=self.models_bucket,
                            Key=features_key
                        )
                        import json
                        metadata = json.loads(features_response["Body"].read())
                        self._feature_names = metadata.get("feature_names", [])
                    except ClientError:
                        logger.warning("Metadata file not found in S3")
                    
                    return True
                    
                except ClientError as e:
                    logger.warning(f"Failed to load model from S3: {e}")
            
            # Try auto-training
            if self.auto_train:
                logger.info("No model found, attempting auto-training...")
                if self._train_model():
                    # Retry loading after training
                    return self.load_model(force_reload=True)
            
            logger.warning("No model available, will use FPL fallback predictions")
            return False
            
        except ImportError as e:
            logger.error(f"Required library not available: {e}")
            raise ModelLoadError(f"ML library not available: {e}")
        except Exception as e:
            logger.error(f"Unexpected error loading model: {e}")
            raise ModelLoadError(f"Model load failed: {e}")
    
    def _build_features(
        self,
        player: Dict[str, Any],
        gameweek: int,
        fixtures: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, float]:
        """
        Build feature vector for a player.
        
        Args:
            player: Player data from FPL API
            gameweek: Target gameweek
            fixtures: Optional fixture data
        
        Returns:
            Dictionary of feature name -> value
        """
        features = {
            "price": player.get("now_cost", 50) / 10.0,
            "total_points": float(player.get("total_points", 0)),
            "points_per_game": float(player.get("points_per_game", 0)),
            "form": float(player.get("form", 0)),
            "selected_by_percent": float(player.get("selected_by_percent", 0)),
            "minutes": float(player.get("minutes", 0)),
            "goals_scored": float(player.get("goals_scored", 0)),
            "assists": float(player.get("assists", 0)),
            "clean_sheets": float(player.get("clean_sheets", 0)),
            "goals_conceded": float(player.get("goals_conceded", 0)),
            "bonus": float(player.get("bonus", 0)),
            "bps": float(player.get("bps", 0)),
            "influence": float(player.get("influence", 0)),
            "creativity": float(player.get("creativity", 0)),
            "threat": float(player.get("threat", 0)),
            "ict_index": float(player.get("ict_index", 0)),
            "element_type": float(player.get("element_type", 1)),
            "team": float(player.get("team", 1)),
            "chance_of_playing": float(player.get("chance_of_playing_next_round", 100) or 100),
            "ep_this": float(player.get("ep_this", 0) or 0),
            "ep_next": float(player.get("ep_next", 0) or 0),
            "gameweek": float(gameweek),
        }
        
        # Add fixture difficulty if available
        if fixtures:
            player_team = player.get("team", 0)
            next_fixtures = [
                f for f in fixtures
                if f.get("event") == gameweek and (f.get("team_h") == player_team or f.get("team_a") == player_team)
            ]
            if next_fixtures:
                fixture = next_fixtures[0]
                is_home = fixture.get("team_h") == player_team
                features["is_home"] = 1.0 if is_home else 0.0
                features["fixture_difficulty"] = float(
                    fixture.get("team_h_difficulty" if is_home else "team_a_difficulty", 3)
                )
            else:
                features["is_home"] = 0.5
                features["fixture_difficulty"] = 3.0
        
        return features
    
    def predict(
        self,
        players: List[Dict[str, Any]],
        gameweek: int,
        horizon: int = 1,
        fixtures: Optional[List[Dict[str, Any]]] = None,
    ) -> List[PlayerPrediction]:
        """
        Generate expected points predictions for a list of players.
        
        Args:
            players: List of player data from FPL API
            gameweek: Target gameweek
            horizon: Number of gameweeks to predict (for multi-week)
            fixtures: Optional fixture data
        
        Returns:
            List of PlayerPrediction objects
        """
        predictions = []
        
        for player in players:
            try:
                if self._model is not None:
                    # Use actual model
                    features = self._build_features(player, gameweek, fixtures)
                    
                    # Convert to array in expected order
                    if self._feature_names:
                        feature_values = [features.get(f, 0.0) for f in self._feature_names]
                    else:
                        feature_values = list(features.values())
                    
                    import numpy as np
                    X = np.array([feature_values])
                    xpts = float(self._model.predict(X)[0])
                else:
                    # Use FPL's own expected points as fallback
                    ep_this = player.get("ep_this", 0) or 0
                    ep_next = player.get("ep_next", 0) or 0
                    xpts = float(ep_next) if ep_next else float(ep_this)
                
                # Build multi-week predictions with decay
                ep_by_week = {}
                for w in range(1, horizon + 1):
                    # Simple decay model for future weeks
                    decay = 0.95 ** (w - 1)
                    ep_by_week[w] = round(xpts * decay, 2)
                
                position_map = {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}
                
                predictions.append(PlayerPrediction(
                    player_id=player["id"],
                    name=player.get("web_name", "Unknown"),
                    position=position_map.get(player.get("element_type", 1), "UNK"),
                    club_id=player.get("team", 0),
                    price=player.get("now_cost", 50) / 10.0,
                    expected_points=round(xpts, 2),
                    expected_minutes=float(player.get("minutes", 0)) / max(gameweek - 1, 1) if gameweek > 1 else 90.0,
                    ep_by_week=ep_by_week if horizon > 1 else None,
                ))
                
            except Exception as e:
                logger.warning(f"Failed to predict for player {player.get('id')}: {e}")
                # Return fallback prediction
                predictions.append(PlayerPrediction(
                    player_id=player.get("id", 0),
                    name=player.get("web_name", "Unknown"),
                    position="UNK",
                    club_id=player.get("team", 0),
                    price=player.get("now_cost", 50) / 10.0,
                    expected_points=float(player.get("ep_next", 0) or player.get("ep_this", 0) or 2.0),
                ))
        
        return predictions
    
    def predict_from_parquet(
        self,
        s3_uri: str,
    ) -> List[PlayerPrediction]:
        """
        Load predictions from a pre-computed parquet file.
        
        Args:
            s3_uri: S3 URI to parquet file with predictions
        
        Returns:
            List of PlayerPrediction objects
        """
        import pandas as pd
        from urllib.parse import urlparse
        
        parsed = urlparse(s3_uri)
        bucket = parsed.netloc
        key = parsed.path.lstrip("/")
        
        try:
            response = self.s3_client.get_object(Bucket=bucket, Key=key)
            df = pd.read_parquet(io.BytesIO(response["Body"].read()))
            
            predictions = []
            ep_cols = [c for c in df.columns if c.startswith("ep_w")]
            
            for _, row in df.iterrows():
                ep_by_week = None
                if ep_cols:
                    weeks = sorted(int(c.split("ep_w")[1]) for c in ep_cols)
                    ep_by_week = {w: float(row.get(f"ep_w{w}", 0)) for w in weeks}
                    xpts = ep_by_week.get(1, 0)
                else:
                    xpts = float(row.get("expected_points", 0))
                
                predictions.append(PlayerPrediction(
                    player_id=int(row["player_id"]),
                    name=str(row["name"]),
                    position=str(row["position"]),
                    club_id=int(row["club_id"]),
                    price=float(row["price"]),
                    expected_points=xpts,
                    ep_by_week=ep_by_week,
                ))
            
            return predictions
            
        except Exception as e:
            logger.error(f"Failed to load predictions from parquet: {e}")
            raise InferenceError(f"Failed to load predictions: {e}")

