"""
FPL Data Pipeline - Fetches and prepares training data from FPL API.

This module handles:
1. Fetching historical player data from FPL API
2. Building features for ML training
3. Saving processed data for training
"""

import os
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any, List
import asyncio

import pandas as pd
import numpy as np
import aiohttp

logger = logging.getLogger(__name__)

FPL_API_BASE = "https://fantasy.premierleague.com/api"


class FPLDataPipeline:
    """Pipeline for fetching and processing FPL data for ML training."""
    
    def __init__(self, output_dir: str = "./data"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._session: Optional[aiohttp.ClientSession] = None
    
    async def __aenter__(self):
        import ssl
        import certifi
        
        # Create SSL context with certifi certificates
        ssl_context = ssl.create_default_context(cafile=certifi.where())
        connector = aiohttp.TCPConnector(ssl=ssl_context)
        self._session = aiohttp.ClientSession(connector=connector)
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._session:
            await self._session.close()
    
    async def _fetch(self, endpoint: str) -> Dict[str, Any]:
        """Fetch data from FPL API."""
        url = f"{FPL_API_BASE}/{endpoint}"
        async with self._session.get(url) as response:
            response.raise_for_status()
            return await response.json()
    
    async def fetch_bootstrap(self) -> Dict[str, Any]:
        """Fetch main bootstrap-static data."""
        logger.info("Fetching bootstrap-static data...")
        return await self._fetch("bootstrap-static/")
    
    async def fetch_fixtures(self) -> List[Dict[str, Any]]:
        """Fetch all fixtures."""
        logger.info("Fetching fixtures...")
        return await self._fetch("fixtures/")
    
    async def fetch_player_history(self, player_id: int) -> Dict[str, Any]:
        """Fetch detailed history for a player."""
        return await self._fetch(f"element-summary/{player_id}/")
    
    async def fetch_gameweek_live(self, gameweek: int) -> Dict[str, Any]:
        """Fetch live data for a gameweek."""
        return await self._fetch(f"event/{gameweek}/live/")
    
    def build_features(
        self,
        bootstrap: Dict[str, Any],
        fixtures: List[Dict[str, Any]],
    ) -> pd.DataFrame:
        """
        Build feature DataFrame from FPL data.
        
        Features include:
        - Player attributes (price, position, team)
        - Performance metrics (form, points, minutes)
        - Historical averages
        - Fixture difficulty
        """
        elements = bootstrap.get("elements", [])
        teams = {t["id"]: t for t in bootstrap.get("teams", [])}
        positions = {p["id"]: p["singular_name_short"] for p in bootstrap.get("element_types", [])}
        
        # Get current gameweek
        events = bootstrap.get("events", [])
        current_gw = next((e["id"] for e in events if e.get("is_current")), 1)
        
        # Build fixture difficulty lookup
        fixture_difficulty = {}
        for f in fixtures:
            gw = f.get("event")
            if gw:
                if gw not in fixture_difficulty:
                    fixture_difficulty[gw] = {}
                fixture_difficulty[gw][f["team_h"]] = {
                    "opponent": f["team_a"],
                    "is_home": True,
                    "difficulty": f.get("team_h_difficulty", 3),
                }
                fixture_difficulty[gw][f["team_a"]] = {
                    "opponent": f["team_h"],
                    "is_home": False,
                    "difficulty": f.get("team_a_difficulty", 3),
                }
        
        records = []
        for player in elements:
            player_id = player["id"]
            team_id = player["team"]
            pos_id = player["element_type"]
            
            # Base features
            record = {
                "player_id": player_id,
                "name": player.get("web_name", ""),
                "team_id": team_id,
                "position": positions.get(pos_id, "UNK"),
                "element_type": pos_id,
                "price": player.get("now_cost", 50) / 10.0,
                
                # Performance features
                "total_points": float(player.get("total_points", 0)),
                "points_per_game": float(player.get("points_per_game", 0) or 0),
                "form": float(player.get("form", 0) or 0),
                "selected_by_percent": float(player.get("selected_by_percent", 0) or 0),
                "minutes": float(player.get("minutes", 0)),
                "goals_scored": float(player.get("goals_scored", 0)),
                "assists": float(player.get("assists", 0)),
                "clean_sheets": float(player.get("clean_sheets", 0)),
                "goals_conceded": float(player.get("goals_conceded", 0)),
                "own_goals": float(player.get("own_goals", 0)),
                "penalties_saved": float(player.get("penalties_saved", 0)),
                "penalties_missed": float(player.get("penalties_missed", 0)),
                "yellow_cards": float(player.get("yellow_cards", 0)),
                "red_cards": float(player.get("red_cards", 0)),
                "saves": float(player.get("saves", 0)),
                "bonus": float(player.get("bonus", 0)),
                "bps": float(player.get("bps", 0)),
                
                # Advanced metrics
                "influence": float(player.get("influence", 0) or 0),
                "creativity": float(player.get("creativity", 0) or 0),
                "threat": float(player.get("threat", 0) or 0),
                "ict_index": float(player.get("ict_index", 0) or 0),
                "influence_rank": float(player.get("influence_rank", 0) or 0),
                "creativity_rank": float(player.get("creativity_rank", 0) or 0),
                "threat_rank": float(player.get("threat_rank", 0) or 0),
                "ict_index_rank": float(player.get("ict_index_rank", 0) or 0),
                
                # Expected stats
                "expected_goals": float(player.get("expected_goals", 0) or 0),
                "expected_assists": float(player.get("expected_assists", 0) or 0),
                "expected_goal_involvements": float(player.get("expected_goal_involvements", 0) or 0),
                "expected_goals_conceded": float(player.get("expected_goals_conceded", 0) or 0),
                
                # Availability
                "chance_of_playing": float(player.get("chance_of_playing_next_round", 100) or 100),
                "status": player.get("status", "a"),
                "news": player.get("news", ""),
                
                # FPL expected points (for comparison/fallback)
                "ep_this": float(player.get("ep_this", 0) or 0),
                "ep_next": float(player.get("ep_next", 0) or 0),
                
                # Gameweek info
                "gameweek": current_gw,
            }
            
            # Add fixture info for next gameweek
            if current_gw in fixture_difficulty and team_id in fixture_difficulty[current_gw]:
                fix = fixture_difficulty[current_gw][team_id]
                record["is_home"] = 1.0 if fix["is_home"] else 0.0
                record["fixture_difficulty"] = float(fix["difficulty"])
                record["opponent_team"] = fix["opponent"]
            else:
                record["is_home"] = 0.5
                record["fixture_difficulty"] = 3.0
                record["opponent_team"] = 0
            
            # Derived features
            if current_gw > 1:
                record["minutes_per_game"] = record["minutes"] / (current_gw - 1)
                record["goals_per_90"] = (record["goals_scored"] / record["minutes"] * 90) if record["minutes"] > 0 else 0
                record["assists_per_90"] = (record["assists"] / record["minutes"] * 90) if record["minutes"] > 0 else 0
                record["points_per_90"] = (record["total_points"] / record["minutes"] * 90) if record["minutes"] > 0 else 0
            else:
                record["minutes_per_game"] = 0
                record["goals_per_90"] = 0
                record["assists_per_90"] = 0
                record["points_per_90"] = 0
            
            # Team strength
            team = teams.get(team_id, {})
            record["team_strength_overall"] = float(team.get("strength_overall_home", 1000) + team.get("strength_overall_away", 1000)) / 2
            record["team_strength_attack"] = float(team.get("strength_attack_home", 1000) + team.get("strength_attack_away", 1000)) / 2
            record["team_strength_defence"] = float(team.get("strength_defence_home", 1000) + team.get("strength_defence_away", 1000)) / 2
            
            records.append(record)
        
        df = pd.DataFrame(records)
        
        # Add rolling averages (simulated with current season data)
        df["form_rank"] = df.groupby("element_type")["form"].rank(pct=True)
        df["ppg_rank"] = df.groupby("element_type")["points_per_game"].rank(pct=True)
        df["price_rank"] = df.groupby("element_type")["price"].rank(pct=True)
        
        logger.info(f"Built features for {len(df)} players")
        return df
    
    async def run_pipeline(self) -> pd.DataFrame:
        """
        Run the full data pipeline:
        1. Fetch data from FPL API
        2. Build features
        3. Save to disk
        """
        logger.info("Starting data pipeline...")
        
        # Fetch data
        bootstrap = await self.fetch_bootstrap()
        fixtures = await self.fetch_fixtures()
        
        # Save raw data
        raw_dir = self.output_dir / "raw"
        raw_dir.mkdir(exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        with open(raw_dir / f"bootstrap_{timestamp}.json", "w") as f:
            json.dump(bootstrap, f)
        with open(raw_dir / f"fixtures_{timestamp}.json", "w") as f:
            json.dump(fixtures, f)
        
        # Build features
        df = self.build_features(bootstrap, fixtures)
        
        # Save processed data
        features_path = self.output_dir / "features.parquet"
        df.to_parquet(features_path, index=False)
        logger.info(f"Saved features to {features_path}")
        
        # Also save as CSV for debugging
        df.to_csv(self.output_dir / "features.csv", index=False)
        
        return df


async def fetch_training_data(output_dir: str = "./data") -> pd.DataFrame:
    """Convenience function to fetch and process training data."""
    async with FPLDataPipeline(output_dir) as pipeline:
        return await pipeline.run_pipeline()


def run_data_pipeline(output_dir: str = "./data") -> pd.DataFrame:
    """Synchronous wrapper for data pipeline."""
    return asyncio.run(fetch_training_data(output_dir))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    df = run_data_pipeline("./backend/data")
    print(f"Fetched data for {len(df)} players")
    print(df.head())

