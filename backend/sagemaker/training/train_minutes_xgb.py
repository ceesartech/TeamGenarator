#!/usr/bin/env python3
"""
SageMaker Training Script: XGBoost Model for Expected Minutes

This script trains an XGBoost model to predict expected minutes for FPL players.
Predicting minutes is important for expected points as it determines if a player
will likely feature and earn points.

Usage:
    # Local training
    python train_minutes_xgb.py --local-dev --data-path ./data/features.parquet
    
    # SageMaker training (environment variables set by SageMaker)
    python train_minutes_xgb.py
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


# Feature columns for minutes prediction
FEATURE_COLUMNS = [
    # Price and ownership
    "price",
    "selected_by_percent",
    
    # Playing time history
    "minutes",
    "minutes_per_game",
    "starts",
    
    # Performance (correlates with playing time)
    "total_points",
    "points_per_game",
    "form",
    
    # Team strength
    "team_strength",
    
    # Availability
    "chance_of_playing",
    "status_encoded",
    
    # Position
    "position_encoded",
    
    # Fixture context
    "fdr_w1",
    "is_home_w1",
]

TARGET_COLUMN = "actual_minutes"


def load_training_data(data_path: str) -> pd.DataFrame:
    """Load training data from parquet files."""
    logger.info(f"Loading data from {data_path}")
    
    if data_path.endswith(".parquet"):
        df = pd.read_parquet(data_path)
    elif data_path.endswith(".csv"):
        df = pd.read_csv(data_path)
    else:
        df = pd.concat([
            pd.read_parquet(f"{data_path}/{f}")
            for f in os.listdir(data_path)
            if f.endswith(".parquet")
        ])
    
    if TARGET_COLUMN not in df.columns:
        # Use average minutes per game as proxy
        logger.warning("No actual minutes column, using minutes_per_game as proxy")
        df[TARGET_COLUMN] = df.get("minutes_per_game", 45) * (df.get("chance_of_playing", 100) / 100)
    
    return df


def encode_features(df: pd.DataFrame) -> pd.DataFrame:
    """Encode categorical features."""
    # Position encoding
    position_map = {"GK": 1, "DEF": 2, "MID": 3, "FWD": 4}
    df["position_encoded"] = df["position"].map(position_map).fillna(3)
    
    # Status encoding
    status_map = {"a": 1.0, "d": 0.5, "i": 0.25, "s": 0.0, "u": 0.0}
    df["status_encoded"] = df.get("status", "a").map(status_map).fillna(0.5)
    
    return df


def prepare_features(df: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray, List[str]]:
    """Prepare feature matrix and target vector."""
    df = encode_features(df)
    
    # Ensure derived features exist
    if "minutes_per_game" not in df.columns:
        gameweek = 20  # Approximate mid-season
        df["minutes_per_game"] = df.get("minutes", 0) / gameweek
    
    # Select available feature columns
    available_features = [c for c in FEATURE_COLUMNS if c in df.columns]
    
    # Fill missing values
    for col in available_features:
        if df[col].isnull().any():
            df[col] = df[col].fillna(df[col].median() if df[col].median() == df[col].median() else 0)
    
    X = df[available_features].values
    y = df[TARGET_COLUMN].values
    
    # Clip target to valid range (0-90 minutes)
    y = np.clip(y, 0, 90)
    
    # Remove NaN rows
    valid_mask = ~(np.isnan(X).any(axis=1) | np.isnan(y))
    X = X[valid_mask]
    y = y[valid_mask]
    
    logger.info(f"Prepared {len(X)} samples with {len(available_features)} features")
    
    return X, y, available_features


def train_model(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    hyperparams: Dict,
) -> Tuple:
    """Train XGBoost model for minutes prediction."""
    try:
        import xgboost as xgb
        
        model = xgb.XGBRegressor(
            n_estimators=hyperparams.get("n_estimators", 150),
            max_depth=hyperparams.get("max_depth", 5),
            learning_rate=hyperparams.get("learning_rate", 0.1),
            subsample=hyperparams.get("subsample", 0.8),
            colsample_bytree=hyperparams.get("colsample_bytree", 0.8),
            min_child_weight=hyperparams.get("min_child_weight", 5),
            random_state=42,
            n_jobs=-1,
        )
        
        model.fit(
            X_train, y_train,
            eval_set=[(X_val, y_val)],
            verbose=True,
        )
        
    except ImportError:
        logger.warning("XGBoost not available, using sklearn")
        from sklearn.ensemble import GradientBoostingRegressor
        
        model = GradientBoostingRegressor(
            n_estimators=hyperparams.get("n_estimators", 150),
            max_depth=hyperparams.get("max_depth", 5),
            learning_rate=hyperparams.get("learning_rate", 0.1),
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
        "val_mae": mean_absolute_error(y_val, y_pred_val),
        "val_rmse": np.sqrt(mean_squared_error(y_val, y_pred_val)),
        "val_r2": r2_score(y_val, y_pred_val),
    }
    
    logger.info(f"Validation MAE: {metrics['val_mae']:.2f} minutes")
    logger.info(f"Validation RMSE: {metrics['val_rmse']:.2f} minutes")
    
    return model, metrics


def save_model(model, feature_names: List[str], metrics: Dict, output_dir: str):
    """Save trained model and metadata."""
    os.makedirs(output_dir, exist_ok=True)
    
    model_path = os.path.join(output_dir, "model.joblib")
    joblib.dump(model, model_path)
    
    features_path = os.path.join(output_dir, "feature_names.json")
    with open(features_path, "w") as f:
        json.dump(feature_names, f)
    
    metadata = {
        "trained_at": datetime.utcnow().isoformat(),
        "model_type": "minutes_prediction",
        "feature_count": len(feature_names),
        "metrics": metrics,
    }
    
    metadata_path = os.path.join(output_dir, "metadata.json")
    with open(metadata_path, "w") as f:
        json.dump(metadata, f, indent=2)
    
    logger.info(f"Model saved to {output_dir}")


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description="Train minutes prediction model")
    
    parser.add_argument("--local-dev", action="store_true")
    parser.add_argument(
        "--data-path",
        type=str,
        default=os.environ.get("SM_CHANNEL_TRAINING", "/opt/ml/input/data/training")
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=os.environ.get("SM_MODEL_DIR", "/opt/ml/model")
    )
    parser.add_argument("--n-estimators", type=int, default=150)
    parser.add_argument("--max-depth", type=int, default=5)
    parser.add_argument("--learning-rate", type=float, default=0.1)
    parser.add_argument("--test-size", type=float, default=0.2)
    
    return parser.parse_args()


def main():
    """Main training function."""
    args = parse_args()
    
    logger.info("=" * 60)
    logger.info("FPL Minutes Prediction - XGBoost Training")
    logger.info("=" * 60)
    
    # Create synthetic data for local development if needed
    if args.local_dev and not os.path.exists(args.data_path):
        np.random.seed(42)
        n_samples = 1000
        
        df = pd.DataFrame({
            "player_id": range(n_samples),
            "position": np.random.choice(["GK", "DEF", "MID", "FWD"], n_samples),
            "price": np.random.uniform(4.0, 15.0, n_samples),
            "minutes": np.random.randint(0, 2000, n_samples),
            "starts": np.random.randint(0, 25, n_samples),
            "total_points": np.random.randint(0, 200, n_samples),
            "points_per_game": np.random.uniform(0, 10, n_samples),
            "form": np.random.uniform(0, 10, n_samples),
            "selected_by_percent": np.random.uniform(0, 50, n_samples),
            "team_strength": np.random.randint(1, 6, n_samples),
            "chance_of_playing": np.random.choice([0, 25, 50, 75, 100], n_samples),
            "status": np.random.choice(["a", "d", "i"], n_samples, p=[0.85, 0.1, 0.05]),
            "fdr_w1": np.random.randint(1, 6, n_samples),
            "is_home_w1": np.random.choice([0, 1], n_samples),
        })
        
        df["minutes_per_game"] = df["minutes"] / 20
        df["actual_minutes"] = (
            60 + 
            df["form"] * 2 +
            (df["chance_of_playing"] / 100) * 20 +
            np.random.normal(0, 10, n_samples)
        ).clip(0, 90)
        
        os.makedirs(os.path.dirname(args.data_path) or ".", exist_ok=True)
        df.to_parquet(args.data_path)
        logger.info(f"Created synthetic data")
    
    df = load_training_data(args.data_path)
    X, y, feature_names = prepare_features(df)
    
    from sklearn.model_selection import train_test_split
    X_train, X_val, y_train, y_val = train_test_split(
        X, y, test_size=args.test_size, random_state=42
    )
    
    hyperparams = {
        "n_estimators": args.n_estimators,
        "max_depth": args.max_depth,
        "learning_rate": args.learning_rate,
    }
    
    model, metrics = train_model(X_train, y_train, X_val, y_val, hyperparams)
    save_model(model, feature_names, metrics, args.output_dir)
    
    logger.info("Training complete!")


if __name__ == "__main__":
    main()

