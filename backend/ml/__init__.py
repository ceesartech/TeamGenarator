"""
FPL Optimizer - Machine Learning Module

Environment-aware ML training and inference.
"""

from .training import MLTrainer, TrainingConfig, train_xpts_model, ensure_models_exist
from .inference import ModelRegistry, ExpectedPointsPredictor
from .data_pipeline import FPLDataPipeline, fetch_training_data, run_data_pipeline

__all__ = [
    # Training
    "MLTrainer",
    "TrainingConfig",
    "train_xpts_model",
    "ensure_models_exist",
    # Inference
    "ModelRegistry",
    "ExpectedPointsPredictor",
    # Data Pipeline
    "FPLDataPipeline",
    "fetch_training_data",
    "run_data_pipeline",
]

