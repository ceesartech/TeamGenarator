"""
Unit tests for the FPL Optimizer core module.
"""

import pytest
from fpl_opt.domain import Player, Squad, OptimizationResult
from fpl_opt.positions import Position
from fpl_opt.config import OptimizerConfig
from fpl_opt.optimizer import SquadOptimizer
from fpl_opt.advice import TransferAdvisor
from fpl_opt.captaincy import CaptainPolicy
from fpl_opt.exceptions import OptimizerException


# ============ Fixtures ============

@pytest.fixture
def sample_players():
    """Create a sample set of players for testing."""
    players = []
    
    # Goalkeepers (3 - need extra for exclusion test)
    players.append(Player(1, "Goalkeeper A", 1, Position.GK, 5.0, {1: 4.0, 2: 3.5}))
    players.append(Player(2, "Goalkeeper B", 2, Position.GK, 4.5, {1: 3.5, 2: 3.0}))
    players.append(Player(100, "Goalkeeper C", 3, Position.GK, 4.0, {1: 3.0, 2: 2.5}))
    
    # Defenders (5)
    for i in range(3, 8):
        players.append(Player(i, f"Defender {i-2}", i % 5 + 1, Position.DEF, 5.0 + (i-3)*0.5, {1: 4.5, 2: 4.0}))
    
    # Midfielders (5)
    for i in range(8, 13):
        players.append(Player(i, f"Midfielder {i-7}", (i+1) % 5 + 1, Position.MID, 7.0 + (i-8)*0.5, {1: 5.5, 2: 5.0}))
    
    # Forwards (3)
    for i in range(13, 16):
        players.append(Player(i, f"Forward {i-12}", (i+2) % 5 + 1, Position.FWD, 9.0 + (i-13)*0.5, {1: 6.5, 2: 6.0}))
    
    # Extra players for flexibility
    for i in range(16, 25):
        pos = Position.MID if i % 2 == 0 else Position.DEF
        players.append(Player(i, f"Extra {i-15}", (i % 5) + 1, pos, 5.0, {1: 3.0, 2: 2.5}))
    
    return players


@pytest.fixture
def default_config():
    """Create a default optimizer configuration."""
    return OptimizerConfig(
        budget=100.0,
        max_per_club=3,
        horizon=2,
        discount=0.92,
    )


# ============ Position Tests ============

class TestPosition:
    def test_from_string(self):
        assert Position.from_any("GK") == Position.GK
        assert Position.from_any("DEF") == Position.DEF
        assert Position.from_any("MID") == Position.MID
        assert Position.from_any("FWD") == Position.FWD
    
    def test_from_string_case_insensitive(self):
        assert Position.from_any("gk") == Position.GK
        assert Position.from_any("Gk") == Position.GK
    
    def test_from_alias(self):
        assert Position.from_any("GOALKEEPER") == Position.GK
        assert Position.from_any("DEFENDER") == Position.DEF
        assert Position.from_any("MIDFIELDER") == Position.MID
        assert Position.from_any("FORWARD") == Position.FWD
    
    def test_invalid_position(self):
        with pytest.raises(ValueError):
            Position.from_any("INVALID")


# ============ Config Tests ============

class TestOptimizerConfig:
    def test_default_values(self):
        config = OptimizerConfig()
        assert config.budget == 100.0
        assert config.max_per_club == 3
        assert config.horizon == 6
        assert config.discount == 0.92
    
    def test_custom_values(self):
        config = OptimizerConfig(
            budget=90.0,
            max_per_club=2,
            horizon=4,
            discount=0.95,
        )
        assert config.budget == 90.0
        assert config.max_per_club == 2
        assert config.horizon == 4
        assert config.discount == 0.95
    
    def test_positions_quota_conversion(self):
        config = OptimizerConfig(
            positions_quota={"GK": 2, "DEF": 5, "MID": 5, "FWD": 3}
        )
        assert config.positions_quota[Position.GK] == 2
        assert config.positions_quota[Position.DEF] == 5
    
    def test_captain_positions_conversion(self):
        config = OptimizerConfig(
            captain_allowed_positions=["MID", "FWD"]
        )
        assert Position.MID in config.captain_allowed_positions
        assert Position.FWD in config.captain_allowed_positions


# ============ Captaincy Tests ============

class TestCaptainPolicy:
    def test_no_restrictions(self):
        policy = CaptainPolicy(None)
        player = Player(1, "Test", 1, Position.GK, 5.0, {1: 4.0})
        assert policy.is_allowed(player) is True
    
    def test_with_restrictions(self):
        policy = CaptainPolicy([Position.MID, Position.FWD])
        
        gk = Player(1, "GK", 1, Position.GK, 5.0, {1: 4.0})
        mid = Player(2, "MID", 1, Position.MID, 7.0, {1: 6.0})
        fwd = Player(3, "FWD", 1, Position.FWD, 9.0, {1: 7.0})
        
        assert policy.is_allowed(gk) is False
        assert policy.is_allowed(mid) is True
        assert policy.is_allowed(fwd) is True


# ============ Transfer Advisor Tests ============

class TestTransferAdvisor:
    def test_no_transfers_needed(self):
        current = [1, 2, 3, 4, 5]
        optimal = [1, 2, 3, 4, 5]
        
        advice = TransferAdvisor.suggest(current, optimal, free_transfers=1)
        
        assert advice["in"] == []
        assert advice["out"] == []
        assert advice["hits"] == 0
        assert advice["points_penalty"] == 0
    
    def test_single_transfer_free(self):
        current = [1, 2, 3, 4, 5]
        optimal = [1, 2, 3, 4, 6]
        
        advice = TransferAdvisor.suggest(current, optimal, free_transfers=1)
        
        assert 5 in advice["out"]
        assert 6 in advice["in"]
        assert advice["hits"] == 0
        assert advice["points_penalty"] == 0
    
    def test_transfer_with_hit(self):
        current = [1, 2, 3, 4, 5]
        optimal = [1, 2, 6, 7, 8]
        
        advice = TransferAdvisor.suggest(current, optimal, free_transfers=1, hit_cost=4)
        
        assert len(advice["out"]) == 3
        assert len(advice["in"]) == 3
        assert advice["hits"] == 2
        assert advice["points_penalty"] == 8


# ============ Optimizer Tests ============

class TestSquadOptimizer:
    def test_basic_optimization(self, sample_players, default_config):
        optimizer = SquadOptimizer(sample_players, default_config)
        result = optimizer.optimize()
        
        assert result is not None
        assert len(result.squad.players) == 15
        assert result.objective_value > 0
    
    def test_position_constraints(self, sample_players, default_config):
        optimizer = SquadOptimizer(sample_players, default_config)
        result = optimizer.optimize()
        
        positions = {}
        for player in result.squad.players:
            positions[player.position] = positions.get(player.position, 0) + 1
        
        assert positions[Position.GK] == 2
        assert positions[Position.DEF] == 5
        assert positions[Position.MID] == 5
        assert positions[Position.FWD] == 3
    
    def test_budget_constraint(self, sample_players, default_config):
        optimizer = SquadOptimizer(sample_players, default_config)
        result = optimizer.optimize()
        
        total_cost = sum(p.price for p in result.squad.players)
        assert total_cost <= default_config.budget
    
    def test_club_constraint(self, sample_players, default_config):
        optimizer = SquadOptimizer(sample_players, default_config)
        result = optimizer.optimize()
        
        club_counts = {}
        for player in result.squad.players:
            club_counts[player.club_id] = club_counts.get(player.club_id, 0) + 1
        
        for count in club_counts.values():
            assert count <= default_config.max_per_club
    
    def test_captain_selection(self, sample_players, default_config):
        optimizer = SquadOptimizer(sample_players, default_config)
        result = optimizer.optimize()
        
        # Should have a captain for each week in horizon
        for week in range(1, default_config.horizon + 1):
            if week in result.squad.captain_by_week:
                captain_id = result.squad.captain_by_week[week]
                # Captain should be in squad
                assert any(p.player_id == captain_id for p in result.squad.players)
    
    def test_must_include_constraint(self, sample_players, default_config):
        must_include = [sample_players[0].player_id]  # First GK
        config = OptimizerConfig(
            budget=default_config.budget,
            max_per_club=default_config.max_per_club,
            horizon=default_config.horizon,
            discount=default_config.discount,
            must_include_ids=must_include
        )
        
        optimizer = SquadOptimizer(sample_players, config)
        result = optimizer.optimize()
        
        squad_ids = [p.player_id for p in result.squad.players]
        assert sample_players[0].player_id in squad_ids
    
    def test_must_exclude_constraint(self, sample_players, default_config):
        must_exclude = [sample_players[0].player_id]  # First GK
        config = OptimizerConfig(
            budget=default_config.budget,
            max_per_club=default_config.max_per_club,
            horizon=default_config.horizon,
            discount=default_config.discount,
            must_exclude_ids=must_exclude
        )
        
        optimizer = SquadOptimizer(sample_players, config)
        result = optimizer.optimize()
        
        squad_ids = [p.player_id for p in result.squad.players]
        assert sample_players[0].player_id not in squad_ids


# ============ Domain Tests ============

class TestSquad:
    def test_get_total_price(self):
        players = [
            Player(1, "P1", 1, Position.GK, 5.0, {1: 4.0}),
            Player(2, "P2", 2, Position.DEF, 5.5, {1: 4.5}),
        ]
        squad = Squad(players=players, captain_by_week={})
        
        assert squad.get_total_price() == 10.5
    
    def test_get_ids(self):
        players = [
            Player(1, "P1", 1, Position.GK, 5.0, {1: 4.0}),
            Player(2, "P2", 2, Position.DEF, 5.5, {1: 4.5}),
        ]
        squad = Squad(players=players, captain_by_week={})
        
        assert squad.get_ids() == [1, 2]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

