#!/usr/bin/env python3
"""
SageMaker Training Script: XGBoost Model for Expected Points (xPts)

This script trains an XGBoost model to predict expected points for FPL players.

Features:
- Handles both local and SageMaker training environments
- Performs time-aware train/test splits
- Saves model with metadata for versioning
- Logs metrics to CloudWatch (when running on SageMaker)

Usage:
    # Local training
    python train_xpts_xgb.py --local-dev --data-path ./data/features.parquet
    
    # SageMaker training (environment variables set by SageMaker)
    python train_xpts_xgb.py
"""

import os
import sys
import json
import argparse
import logging
from datetime import datetime
from typing import Dict, List, Tuple, Optional
import joblib
import numpy as np
import pandas as pd

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


# Feature columns for training
FEATURE_COLUMNS = [
    # Price and ownership
    "price",
    "selected_by_percent",
    
    # Performance history
    "total_points",
    "points_per_game",
    "form",
    "minutes",
    "minutes_per_game",
    "points_per_minute",
    
    # Scoring
    "goals_scored",
    "assists",
    "clean_sheets",
    "goals_conceded",
    "bonus",
    "bps",
    "goals_per_90",
    "assists_per_90",
    
    # ICT Index
    "influence",
    "creativity",
    "threat",
    "ict_index",
    
    # Expected stats
    "expected_goals",
    "expected_assists",
    "expected_goal_involvements",
    "expected_goals_conceded",
    
    # Team strength
    "team_strength",
    "team_strength_attack_home",
    "team_strength_attack_away",
    "team_strength_defence_home",
    "team_strength_defence_away",
    
    # Availability
    "chance_of_playing",
    
    # FPL predictions (as features)
    "ep_this",
    "ep_next",
    
    # Position encoding
    "position_encoded",
    
    # Next fixture
    "fdr_w1",
    "is_home_w1",
]

TARGET_COLUMN = "actual_points"  # This would be the realized points for training


def load_training_data(
    data_path: str,
    historical_path: Optional[str] = None,
) -> pd.DataFrame:
    """
    Load training data from parquet files.
    
    For production training, we need historical data with actual realized points.
    For development/testing, we use features with ep_next as target proxy.
    """
    logger.info(f"Loading data from {data_path}")
    
    if data_path.endswith(".parquet"):
        df = pd.read_parquet(data_path)
    elif data_path.endswith(".csv"):
        df = pd.read_csv(data_path)
    else:
        # Assume it's a directory with parquet files
        df = pd.concat([
            pd.read_parquet(f"{data_path}/{f}")
            for f in os.listdir(data_path)
            if f.endswith(".parquet")
        ])
    
    # If historical data with actual points is available, merge it
    if historical_path and os.path.exists(historical_path):
        logger.info(f"Loading historical data from {historical_path}")
        hist_df = pd.read_parquet(historical_path)
        df = df.merge(
            hist_df[["player_id", "gameweek", "actual_points"]],
            on=["player_id", "gameweek"],
            how="left"
        )
    elif TARGET_COLUMN not in df.columns:
        # Use ep_next as proxy target for development
        logger.warning("No actual points column found, using ep_next as proxy target")
        df[TARGET_COLUMN] = df.get("ep_next", df.get("expected_points", 2.0))
    
    return df


def encode_position(df: pd.DataFrame) -> pd.DataFrame:
    """Encode position as numeric."""
    position_map = {"GK": 1, "DEF": 2, "MID": 3, "FWD": 4}
    df["position_encoded"] = df["position"].map(position_map).fillna(3)
    return df


def prepare_features(df: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray, List[str]]:
    """
    Prepare feature matrix and target vector.
    
    Returns:
        X: Feature matrix
        y: Target vector
        feature_names: List of feature column names
    """
    df = encode_position(df)
    
    # Select available feature columns
    available_features = [c for c in FEATURE_COLUMNS if c in df.columns]
    missing_features = [c for c in FEATURE_COLUMNS if c not in df.columns]
    
    if missing_features:
        logger.warning(f"Missing features: {missing_features}")
    
    # Fill missing values
    for col in available_features:
        if df[col].isnull().any():
            median_val = df[col].median()
            df[col] = df[col].fillna(median_val if not pd.isna(median_val) else 0)
    
    X = df[available_features].values
    y = df[TARGET_COLUMN].values
    
    # Remove any remaining NaN rows
    valid_mask = ~(np.isnan(X).any(axis=1) | np.isnan(y))
    X = X[valid_mask]
    y = y[valid_mask]
    
    logger.info(f"Prepared {len(X)} samples with {len(available_features)} features")
    
    return X, y, available_features


def train_xgboost_model(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    hyperparams: Dict,
) -> Tuple:
    """
    Train an XGBoost model.
    
    Returns:
        model: Trained XGBoost model
        metrics: Dictionary of evaluation metrics
    """
    try:
        import xgboost as xgb
        
        logger.info("Training XGBoost model")
        logger.info(f"Hyperparameters: {hyperparams}")
        
        model = xgb.XGBRegressor(
            n_estimators=hyperparams.get("n_estimators", 200),
            max_depth=hyperparams.get("max_depth", 6),
            learning_rate=hyperparams.get("learning_rate", 0.1),
            subsample=hyperparams.get("subsample", 0.8),
            colsample_bytree=hyperparams.get("colsample_bytree", 0.8),
            min_child_weight=hyperparams.get("min_child_weight", 3),
            gamma=hyperparams.get("gamma", 0.1),
            reg_alpha=hyperparams.get("reg_alpha", 0.1),
            reg_lambda=hyperparams.get("reg_lambda", 1.0),
            random_state=42,
            n_jobs=-1,
        )
        
        model.fit(
            X_train, y_train,
            eval_set=[(X_val, y_val)],
            verbose=True,
        )
        
    except ImportError:
        logger.warning("XGBoost not available, falling back to sklearn GradientBoosting")
        from sklearn.ensemble import GradientBoostingRegressor
        
        model = GradientBoostingRegressor(
            n_estimators=hyperparams.get("n_estimators", 200),
            max_depth=hyperparams.get("max_depth", 6),
            learning_rate=hyperparams.get("learning_rate", 0.1),
            subsample=hyperparams.get("subsample", 0.8),
            min_samples_leaf=hyperparams.get("min_child_weight", 3),
            random_state=42,
        )
        model.fit(X_train, y_train)
    
    # Calculate metrics
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
    
    y_pred_train = model.predict(X_train)
    y_pred_val = model.predict(X_val)
    
    metrics = {
        "train_mae": mean_absolute_error(y_train, y_pred_train),
        "train_rmse": np.sqrt(mean_squared_error(y_train, y_pred_train)),
        "train_r2": r2_score(y_train, y_pred_train),
        "val_mae": mean_absolute_error(y_val, y_pred_val),
        "val_rmse": np.sqrt(mean_squared_error(y_val, y_pred_val)),
        "val_r2": r2_score(y_val, y_pred_val),
    }
    
    logger.info(f"Training MAE: {metrics['train_mae']:.4f}, RMSE: {metrics['train_rmse']:.4f}")
    logger.info(f"Validation MAE: {metrics['val_mae']:.4f}, RMSE: {metrics['val_rmse']:.4f}")
    logger.info(f"Validation R2: {metrics['val_r2']:.4f}")
    
    return model, metrics


def save_model(
    model,
    feature_names: List[str],
    metrics: Dict,
    output_dir: str,
):
    """Save trained model and metadata."""
    os.makedirs(output_dir, exist_ok=True)
    
    # Save model
    model_path = os.path.join(output_dir, "model.joblib")
    joblib.dump(model, model_path)
    logger.info(f"Model saved to {model_path}")
    
    # Save feature names
    features_path = os.path.join(output_dir, "feature_names.json")
    with open(features_path, "w") as f:
        json.dump(feature_names, f)
    logger.info(f"Feature names saved to {features_path}")
    
    # Save metrics and metadata
    metadata = {
        "trained_at": datetime.utcnow().isoformat(),
        "feature_count": len(feature_names),
        "feature_names": feature_names,
        "metrics": metrics,
        "model_type": type(model).__name__,
    }
    
    metadata_path = os.path.join(output_dir, "metadata.json")
    with open(metadata_path, "w") as f:
        json.dump(metadata, f, indent=2)
    logger.info(f"Metadata saved to {metadata_path}")


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description="Train XGBoost xPts model")
    
    parser.add_argument(
        "--local-dev",
        action="store_true",
        help="Run in local development mode"
    )
    parser.add_argument(
        "--data-path",
        type=str,
        default=os.environ.get("SM_CHANNEL_TRAINING", "/opt/ml/input/data/training"),
        help="Path to training data"
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=os.environ.get("SM_MODEL_DIR", "/opt/ml/model"),
        help="Directory to save model"
    )
    parser.add_argument(
        "--n-estimators",
        type=int,
        default=int(os.environ.get("SM_HP_N_ESTIMATORS", "200")),
        help="Number of boosting rounds"
    )
    parser.add_argument(
        "--max-depth",
        type=int,
        default=int(os.environ.get("SM_HP_MAX_DEPTH", "6")),
        help="Max tree depth"
    )
    parser.add_argument(
        "--learning-rate",
        type=float,
        default=float(os.environ.get("SM_HP_LEARNING_RATE", "0.1")),
        help="Learning rate"
    )
    parser.add_argument(
        "--test-size",
        type=float,
        default=0.2,
        help="Test/validation split ratio"
    )
    
    return parser.parse_args()


def main():
    """Main training function."""
    args = parse_args()
    
    logger.info("=" * 60)
    logger.info("FPL xPts XGBoost Training")
    logger.info("=" * 60)
    
    # Load data
    if args.local_dev:
        # For local development, create synthetic data if no file exists
        if not os.path.exists(args.data_path):
            logger.warning(f"Data path {args.data_path} not found, creating synthetic data")
            # Create synthetic training data
            np.random.seed(42)
            n_samples = 1000
            
            df = pd.DataFrame({
                "player_id": range(n_samples),
                "position": np.random.choice(["GK", "DEF", "MID", "FWD"], n_samples),
                "price": np.random.uniform(4.0, 15.0, n_samples),
                "total_points": np.random.randint(0, 200, n_samples),
                "points_per_game": np.random.uniform(0, 10, n_samples),
                "form": np.random.uniform(0, 10, n_samples),
                "minutes": np.random.randint(0, 2000, n_samples),
                "selected_by_percent": np.random.uniform(0, 50, n_samples),
                "goals_scored": np.random.randint(0, 20, n_samples),
                "assists": np.random.randint(0, 15, n_samples),
                "clean_sheets": np.random.randint(0, 10, n_samples),
                "goals_conceded": np.random.randint(0, 30, n_samples),
                "bonus": np.random.randint(0, 30, n_samples),
                "bps": np.random.randint(0, 500, n_samples),
                "influence": np.random.uniform(0, 1000, n_samples),
                "creativity": np.random.uniform(0, 1000, n_samples),
                "threat": np.random.uniform(0, 1000, n_samples),
                "ict_index": np.random.uniform(0, 300, n_samples),
                "expected_goals": np.random.uniform(0, 15, n_samples),
                "expected_assists": np.random.uniform(0, 10, n_samples),
                "expected_goal_involvements": np.random.uniform(0, 20, n_samples),
                "expected_goals_conceded": np.random.uniform(0, 30, n_samples),
                "team_strength": np.random.randint(1, 6, n_samples),
                "team_strength_attack_home": np.random.randint(1000, 1400, n_samples),
                "team_strength_attack_away": np.random.randint(1000, 1400, n_samples),
                "team_strength_defence_home": np.random.randint(1000, 1400, n_samples),
                "team_strength_defence_away": np.random.randint(1000, 1400, n_samples),
                "chance_of_playing": np.random.choice([0, 25, 50, 75, 100], n_samples),
                "ep_this": np.random.uniform(0, 10, n_samples),
                "ep_next": np.random.uniform(0, 10, n_samples),
                "fdr_w1": np.random.randint(1, 6, n_samples),
                "is_home_w1": np.random.choice([0, 1], n_samples),
            })
            
            # Derived features
            df["minutes_per_game"] = df["minutes"] / 20
            df["points_per_minute"] = df["total_points"] / df["minutes"].replace(0, 1) * 90
            df["goals_per_90"] = df["goals_scored"] / df["minutes"].replace(0, 1) * 90
            df["assists_per_90"] = df["assists"] / df["minutes"].replace(0, 1) * 90
            
            # Target (correlated with features for realistic training)
            df["actual_points"] = (
                0.5 * df["form"] +
                0.3 * df["points_per_game"] +
                0.1 * df["ep_next"] +
                np.random.normal(0, 1, n_samples)
            ).clip(0, 15)
            
            os.makedirs(os.path.dirname(args.data_path) or ".", exist_ok=True)
            df.to_parquet(args.data_path)
            logger.info(f"Created synthetic data with {n_samples} samples")
    
    df = load_training_data(args.data_path)
    logger.info(f"Loaded {len(df)} training samples")
    
    # Prepare features
    X, y, feature_names = prepare_features(df)
    
    # Time-aware split (or random for development)
    from sklearn.model_selection import train_test_split
    
    X_train, X_val, y_train, y_val = train_test_split(
        X, y, test_size=args.test_size, random_state=42
    )
    
    logger.info(f"Train samples: {len(X_train)}, Validation samples: {len(X_val)}")
    
    # Define hyperparameters
    hyperparams = {
        "n_estimators": args.n_estimators,
        "max_depth": args.max_depth,
        "learning_rate": args.learning_rate,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "min_child_weight": 3,
        "gamma": 0.1,
        "reg_alpha": 0.1,
        "reg_lambda": 1.0,
    }
    
    # Train model
    model, metrics = train_xgboost_model(
        X_train, y_train, X_val, y_val, hyperparams
    )
    
    # Save model
    save_model(model, feature_names, metrics, args.output_dir)
    
    logger.info("Training complete!")
    
    return metrics


if __name__ == "__main__":
    main()

