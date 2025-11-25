"""
Pytest configuration and shared fixtures for backend tests.
"""

import sys
from pathlib import Path

import pytest

# Add the optimizer source to the path
backend_path = Path(__file__).parent.parent
optimizer_src = backend_path / "optimizer" / "src"
sys.path.insert(0, str(optimizer_src))


@pytest.fixture
def mock_fpl_bootstrap():
    """Mock FPL bootstrap-static data."""
    return {
        "events": [
            {"id": 1, "name": "Gameweek 1", "is_current": False, "is_next": False, "finished": True},
            {"id": 2, "name": "Gameweek 2", "is_current": True, "is_next": False, "finished": False},
            {"id": 3, "name": "Gameweek 3", "is_current": False, "is_next": True, "finished": False},
        ],
        "teams": [
            {"id": 1, "name": "Arsenal", "short_name": "ARS", "strength": 4},
            {"id": 2, "name": "Aston Villa", "short_name": "AVL", "strength": 4},
            {"id": 3, "name": "Bournemouth", "short_name": "BOU", "strength": 3},
            {"id": 4, "name": "Brentford", "short_name": "BRE", "strength": 3},
            {"id": 5, "name": "Brighton", "short_name": "BHA", "strength": 4},
        ],
        "element_types": [
            {"id": 1, "singular_name": "Goalkeeper", "singular_name_short": "GK"},
            {"id": 2, "singular_name": "Defender", "singular_name_short": "DEF"},
            {"id": 3, "singular_name": "Midfielder", "singular_name_short": "MID"},
            {"id": 4, "singular_name": "Forward", "singular_name_short": "FWD"},
        ],
        "elements": [
            {
                "id": 1,
                "first_name": "Aaron",
                "second_name": "Ramsdale",
                "web_name": "Ramsdale",
                "team": 1,
                "element_type": 1,
                "now_cost": 50,
                "total_points": 80,
                "form": "5.0",
                "selected_by_percent": "15.0",
                "ep_next": "4.5",
            },
            {
                "id": 2,
                "first_name": "William",
                "second_name": "Saliba",
                "web_name": "Saliba",
                "team": 1,
                "element_type": 2,
                "now_cost": 55,
                "total_points": 100,
                "form": "6.0",
                "selected_by_percent": "25.0",
                "ep_next": "5.0",
            },
            {
                "id": 3,
                "first_name": "Bukayo",
                "second_name": "Saka",
                "web_name": "Saka",
                "team": 1,
                "element_type": 3,
                "now_cost": 100,
                "total_points": 180,
                "form": "8.0",
                "selected_by_percent": "40.0",
                "ep_next": "7.5",
            },
        ],
    }


@pytest.fixture
def mock_fpl_fixtures():
    """Mock FPL fixtures data."""
    return [
        {
            "id": 1,
            "event": 2,
            "team_h": 1,
            "team_a": 2,
            "team_h_difficulty": 3,
            "team_a_difficulty": 4,
        },
        {
            "id": 2,
            "event": 2,
            "team_h": 3,
            "team_a": 4,
            "team_h_difficulty": 2,
            "team_a_difficulty": 3,
        },
    ]

