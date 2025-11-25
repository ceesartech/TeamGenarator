#!/usr/bin/env python3
"""
SageMaker Processing Script: Feature Engineering for FPL xPts Model

This script processes raw FPL data and generates features for predicting
expected points (xPts) for upcoming gameweeks.

Input:
- BOOTSTRAP_KEY: S3 key to bootstrap-static JSON
- FIXTURES_KEY: S3 key to fixtures JSON
- OUT_PREFIX: S3 prefix for output parquet
- H: Prediction horizon (number of weeks)

Output:
- features.parquet: Per-player-per-gameweek features
- players.parquet: Player predictions for optimization
"""

import os
import json
import logging
from datetime import datetime
from typing import Dict, List, Any, Optional
import boto3
import pandas as pd
import numpy as np

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# S3 client
s3 = boto3.client("s3")


def parse_s3_uri(uri: str) -> tuple:
    """Parse S3 URI into bucket and key."""
    if uri.startswith("s3://"):
        uri = uri[5:]
    parts = uri.split("/", 1)
    return parts[0], parts[1] if len(parts) > 1 else ""


def load_json_from_s3(s3_key: str) -> Dict:
    """Load JSON file from S3."""
    if s3_key.startswith("s3://"):
        bucket, key = parse_s3_uri(s3_key)
    else:
        # Assume it's just a key in the default bucket
        bucket = os.environ.get("RAW_BUCKET", "")
        key = s3_key
    
    logger.info(f"Loading JSON from s3://{bucket}/{key}")
    response = s3.get_object(Bucket=bucket, Key=key)
    return json.loads(response["Body"].read().decode("utf-8"))


def save_parquet_to_s3(df: pd.DataFrame, s3_prefix: str, filename: str):
    """Save DataFrame as parquet to S3."""
    if s3_prefix.startswith("s3://"):
        bucket, prefix = parse_s3_uri(s3_prefix)
    else:
        bucket = os.environ.get("REFINED_BUCKET", "")
        prefix = s3_prefix
    
    key = f"{prefix.rstrip('/')}/{filename}"
    
    # Save to local temp file first
    local_path = f"/tmp/{filename}"
    df.to_parquet(local_path, index=False)
    
    # Upload to S3
    logger.info(f"Saving parquet to s3://{bucket}/{key}")
    s3.upload_file(local_path, bucket, key)
    
    return f"s3://{bucket}/{key}"


def extract_player_features(
    elements: List[Dict],
    teams: List[Dict],
    fixtures: List[Dict],
    element_types: List[Dict],
    current_gw: int,
    horizon: int,
) -> pd.DataFrame:
    """
    Extract features for each player for xPts prediction.
    
    Features include:
    - Basic stats: price, form, total_points, minutes
    - Performance: goals, assists, clean_sheets, bonus
    - Advanced: ICT index, influence, creativity, threat
    - Team context: team strength, fixture difficulty
    - Status: chance of playing, news
    """
    # Create lookup maps
    team_map = {t["id"]: t for t in teams}
    pos_map = {e["id"]: e["singular_name_short"] for e in element_types}
    
    # Calculate fixture difficulties for each team
    fixture_difficulties = calculate_fixture_difficulties(fixtures, current_gw, horizon)
    
    records = []
    
    for player in elements:
        player_id = player["id"]
        team_id = player["team"]
        element_type = player["element_type"]
        
        # Basic info
        record = {
            "player_id": player_id,
            "name": f"{player.get('first_name', '')} {player.get('second_name', '')}".strip(),
            "web_name": player.get("web_name", ""),
            "club_id": team_id,
            "club_name": team_map.get(team_id, {}).get("short_name", ""),
            "position": pos_map.get(element_type, "UNK"),
            "price": player.get("now_cost", 50) / 10.0,
        }
        
        # Performance stats
        record["total_points"] = player.get("total_points", 0)
        record["points_per_game"] = safe_float(player.get("points_per_game", 0))
        record["form"] = safe_float(player.get("form", 0))
        record["selected_by_percent"] = safe_float(player.get("selected_by_percent", 0))
        
        # Minutes and appearances
        record["minutes"] = player.get("minutes", 0)
        record["starts"] = player.get("starts", 0)
        
        # Scoring stats
        record["goals_scored"] = player.get("goals_scored", 0)
        record["assists"] = player.get("assists", 0)
        record["clean_sheets"] = player.get("clean_sheets", 0)
        record["goals_conceded"] = player.get("goals_conceded", 0)
        record["own_goals"] = player.get("own_goals", 0)
        record["penalties_saved"] = player.get("penalties_saved", 0)
        record["penalties_missed"] = player.get("penalties_missed", 0)
        record["yellow_cards"] = player.get("yellow_cards", 0)
        record["red_cards"] = player.get("red_cards", 0)
        record["saves"] = player.get("saves", 0)
        record["bonus"] = player.get("bonus", 0)
        record["bps"] = player.get("bps", 0)
        
        # ICT Index
        record["influence"] = safe_float(player.get("influence", 0))
        record["creativity"] = safe_float(player.get("creativity", 0))
        record["threat"] = safe_float(player.get("threat", 0))
        record["ict_index"] = safe_float(player.get("ict_index", 0))
        
        # xG/xA if available
        record["expected_goals"] = safe_float(player.get("expected_goals", 0))
        record["expected_assists"] = safe_float(player.get("expected_assists", 0))
        record["expected_goal_involvements"] = safe_float(player.get("expected_goal_involvements", 0))
        record["expected_goals_conceded"] = safe_float(player.get("expected_goals_conceded", 0))
        
        # Status
        record["status"] = player.get("status", "a")
        record["chance_of_playing"] = player.get("chance_of_playing_next_round")
        if record["chance_of_playing"] is None:
            record["chance_of_playing"] = 100 if record["status"] == "a" else 0
        
        # FPL's own predictions (useful as features)
        record["ep_this"] = safe_float(player.get("ep_this", 0))
        record["ep_next"] = safe_float(player.get("ep_next", 0))
        
        # Team strength
        team_info = team_map.get(team_id, {})
        record["team_strength"] = team_info.get("strength", 3)
        record["team_strength_overall_home"] = team_info.get("strength_overall_home", 1100)
        record["team_strength_overall_away"] = team_info.get("strength_overall_away", 1100)
        record["team_strength_attack_home"] = team_info.get("strength_attack_home", 1100)
        record["team_strength_attack_away"] = team_info.get("strength_attack_away", 1100)
        record["team_strength_defence_home"] = team_info.get("strength_defence_home", 1100)
        record["team_strength_defence_away"] = team_info.get("strength_defence_away", 1100)
        
        # Fixture difficulties for horizon weeks
        team_fdr = fixture_difficulties.get(team_id, {})
        for w in range(1, horizon + 1):
            gw = current_gw + w - 1
            fdr = team_fdr.get(gw, {"difficulty": 3, "is_home": True})
            record[f"fdr_w{w}"] = fdr["difficulty"]
            record[f"is_home_w{w}"] = 1 if fdr["is_home"] else 0
        
        # Derived features
        games_played = max(current_gw - 1, 1)
        record["minutes_per_game"] = record["minutes"] / games_played
        record["points_per_minute"] = record["total_points"] / max(record["minutes"], 1) * 90
        record["goals_per_90"] = record["goals_scored"] / max(record["minutes"], 1) * 90
        record["assists_per_90"] = record["assists"] / max(record["minutes"], 1) * 90
        
        records.append(record)
    
    return pd.DataFrame(records)


def safe_float(value) -> float:
    """Safely convert value to float."""
    if value is None:
        return 0.0
    try:
        return float(value)
    except (ValueError, TypeError):
        return 0.0


def calculate_fixture_difficulties(
    fixtures: List[Dict],
    current_gw: int,
    horizon: int,
) -> Dict[int, Dict[int, Dict]]:
    """
    Calculate fixture difficulties for each team for upcoming gameweeks.
    
    Returns: {team_id: {gw: {"difficulty": int, "is_home": bool}}}
    """
    result: Dict[int, Dict[int, Dict]] = {}
    
    for fixture in fixtures:
        gw = fixture.get("event")
        if gw is None or gw < current_gw or gw >= current_gw + horizon:
            continue
        
        team_h = fixture["team_h"]
        team_a = fixture["team_a"]
        diff_h = fixture.get("team_h_difficulty", 3)
        diff_a = fixture.get("team_a_difficulty", 3)
        
        # Home team
        if team_h not in result:
            result[team_h] = {}
        result[team_h][gw] = {"difficulty": diff_h, "is_home": True}
        
        # Away team
        if team_a not in result:
            result[team_a] = {}
        result[team_a][gw] = {"difficulty": diff_a, "is_home": False}
    
    return result


def generate_xpts_predictions(
    features_df: pd.DataFrame,
    horizon: int,
) -> pd.DataFrame:
    """
    Generate expected points predictions for each player.
    
    For now, uses a simple heuristic model based on form and FPL's own predictions.
    In production, this would use the trained XGBoost model.
    """
    predictions = features_df.copy()
    
    # Base prediction using FPL's ep_next and form
    predictions["expected_points"] = predictions.apply(
        lambda row: max(
            row["ep_next"],
            row["form"] * 0.8 + row["points_per_game"] * 0.2
        ) * (row["chance_of_playing"] / 100),
        axis=1
    )
    
    # Generate per-week predictions with fixture difficulty adjustment
    for w in range(1, horizon + 1):
        fdr_col = f"fdr_w{w}"
        home_col = f"is_home_w{w}"
        
        if fdr_col in predictions.columns:
            # Adjust for fixture difficulty (lower is easier)
            fdr_adj = predictions[fdr_col].apply(lambda x: 1.15 - 0.1 * x)  # FDR 1 -> 1.05, FDR 5 -> 0.65
            home_adj = predictions[home_col].apply(lambda x: 1.05 if x else 0.95)
            
            # Apply decay for further weeks
            decay = 0.95 ** (w - 1)
            
            predictions[f"ep_w{w}"] = (
                predictions["expected_points"] * fdr_adj * home_adj * decay
            ).round(2)
        else:
            predictions[f"ep_w{w}"] = predictions["expected_points"] * (0.95 ** (w - 1))
    
    return predictions


def main():
    """Main entry point for SageMaker Processing job."""
    logger.info("Starting FPL Feature Engineering")
    
    # Get environment variables
    bootstrap_key = os.environ.get("BOOTSTRAP_KEY", "")
    fixtures_key = os.environ.get("FIXTURES_KEY", "")
    out_prefix = os.environ.get("OUT_PREFIX", "")
    horizon = int(os.environ.get("H", "6"))
    
    if not bootstrap_key or not fixtures_key:
        # Try local paths for development
        if os.path.exists("/opt/ml/processing/input/bootstrap.json"):
            with open("/opt/ml/processing/input/bootstrap.json") as f:
                bootstrap = json.load(f)
        else:
            raise ValueError("BOOTSTRAP_KEY environment variable is required")
    else:
        bootstrap = load_json_from_s3(bootstrap_key)
    
    if fixtures_key:
        fixtures = load_json_from_s3(fixtures_key)
    else:
        fixtures = []
    
    # Extract data
    elements = bootstrap.get("elements", [])
    teams = bootstrap.get("teams", [])
    element_types = bootstrap.get("element_types", [])
    events = bootstrap.get("events", [])
    
    # Determine current gameweek
    current_gw = 1
    for event in events:
        if event.get("is_current"):
            current_gw = event["id"]
            break
        if event.get("is_next"):
            current_gw = event["id"]
    
    logger.info(f"Current gameweek: {current_gw}, Horizon: {horizon}")
    logger.info(f"Processing {len(elements)} players from {len(teams)} teams")
    
    # Extract features
    features_df = extract_player_features(
        elements=elements,
        teams=teams,
        fixtures=fixtures,
        element_types=element_types,
        current_gw=current_gw,
        horizon=horizon,
    )
    
    logger.info(f"Generated {len(features_df)} player feature records")
    
    # Generate predictions
    predictions_df = generate_xpts_predictions(features_df, horizon)
    
    # Select columns for optimizer
    ep_cols = [f"ep_w{w}" for w in range(1, horizon + 1)]
    optimizer_cols = ["player_id", "name", "club_id", "position", "price"] + ep_cols
    optimizer_df = predictions_df[optimizer_cols].copy()
    
    # Save outputs
    if out_prefix:
        features_uri = save_parquet_to_s3(features_df, out_prefix, "features.parquet")
        players_uri = save_parquet_to_s3(optimizer_df, out_prefix, "players.parquet")
        logger.info(f"Saved features to {features_uri}")
        logger.info(f"Saved players to {players_uri}")
    else:
        # Local output for development
        os.makedirs("/opt/ml/processing/output", exist_ok=True)
        features_df.to_parquet("/opt/ml/processing/output/features.parquet", index=False)
        optimizer_df.to_parquet("/opt/ml/processing/output/players.parquet", index=False)
        logger.info("Saved outputs to /opt/ml/processing/output/")
    
    logger.info("Feature engineering complete!")
    
    return {
        "features_records": len(features_df),
        "players_records": len(optimizer_df),
        "horizon": horizon,
        "current_gw": current_gw,
    }


if __name__ == "__main__":
    main()

