"""
Chip Strategy Service - Recommends optimal timing for FPL chips.

Chips:
- Wildcard (2 per season: one before GW20, one after)
- Free Hit (1 per season)
- Triple Captain (1 per season)
- Bench Boost (1 per season)
"""

from dataclasses import dataclass
from typing import Optional
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class ChipType(str, Enum):
    WILDCARD = "wildcard"
    FREE_HIT = "freehit"
    TRIPLE_CAPTAIN = "3xc"
    BENCH_BOOST = "bboost"


@dataclass
class ChipRecommendation:
    """Recommendation for chip usage."""
    chip: ChipType
    recommended_gameweek: int
    confidence: float  # 0.0 to 1.0
    reason: str
    expected_points_gain: float


@dataclass
class FixtureAnalysis:
    """Analysis of fixture difficulty for a team."""
    team_id: int
    team_name: str
    gameweek: int
    opponent_id: int
    opponent_name: str
    is_home: bool
    difficulty: int  # 1-5, lower is easier
    

@dataclass
class ChipStatus:
    """Current status of available chips."""
    wildcard_available: bool
    wildcard_used_gw: Optional[int]
    freehit_available: bool
    freehit_used_gw: Optional[int]
    triple_captain_available: bool
    triple_captain_used_gw: Optional[int]
    bench_boost_available: bool
    bench_boost_used_gw: Optional[int]


class ChipStrategyService:
    """
    Analyzes fixtures and team composition to recommend optimal chip usage.
    """
    
    # Gameweeks typically good for specific chips
    BLANK_GAMEWEEKS: list[int] = []  # Updated dynamically based on fixtures
    DOUBLE_GAMEWEEKS: list[int] = []  # Updated dynamically based on fixtures
    
    # Thresholds for recommendations
    TRIPLE_CAPTAIN_MIN_XPT = 12.0  # Min expected points for TC recommendation
    BENCH_BOOST_MIN_BENCH_XPT = 15.0  # Min total bench xPts for BB
    
    def __init__(self):
        self.fixtures: list[dict] = []
        self.players: list[dict] = []
        
    def update_fixtures(self, fixtures: list[dict]) -> None:
        """Update fixture data for analysis."""
        self.fixtures = fixtures
        self._analyze_blank_and_double_gameweeks()
        
    def update_players(self, players: list[dict]) -> None:
        """Update player data for analysis."""
        self.players = players
        
    def _analyze_blank_and_double_gameweeks(self) -> None:
        """Identify blank and double gameweeks from fixtures."""
        gw_fixture_counts: dict[int, dict[int, int]] = {}  # gw -> team_id -> count
        
        for fixture in self.fixtures:
            gw = fixture.get("event")
            if gw is None:
                continue
                
            if gw not in gw_fixture_counts:
                gw_fixture_counts[gw] = {}
                
            home_team = fixture.get("team_h")
            away_team = fixture.get("team_a")
            
            if home_team:
                gw_fixture_counts[gw][home_team] = gw_fixture_counts[gw].get(home_team, 0) + 1
            if away_team:
                gw_fixture_counts[gw][away_team] = gw_fixture_counts[gw].get(away_team, 0) + 1
        
        self.BLANK_GAMEWEEKS = []
        self.DOUBLE_GAMEWEEKS = []
        
        for gw, team_counts in gw_fixture_counts.items():
            # Blank GW: some teams have 0 fixtures
            teams_with_fixtures = len(team_counts)
            if teams_with_fixtures < 20:  # Not all 20 teams have fixtures
                self.BLANK_GAMEWEEKS.append(gw)
            
            # Double GW: some teams have 2+ fixtures
            if any(count >= 2 for count in team_counts.values()):
                self.DOUBLE_GAMEWEEKS.append(gw)
                
        logger.info(f"Identified blank GWs: {self.BLANK_GAMEWEEKS}")
        logger.info(f"Identified double GWs: {self.DOUBLE_GAMEWEEKS}")
        
    def get_fixture_difficulty(
        self, 
        team_id: int, 
        gameweek: int,
        num_gameweeks: int = 1
    ) -> float:
        """
        Get average fixture difficulty for a team over upcoming gameweeks.
        Returns value between 1-5 (lower is easier).
        """
        difficulties = []
        
        for gw in range(gameweek, gameweek + num_gameweeks):
            for fixture in self.fixtures:
                if fixture.get("event") != gw:
                    continue
                    
                if fixture.get("team_h") == team_id:
                    difficulties.append(fixture.get("team_h_difficulty", 3))
                elif fixture.get("team_a") == team_id:
                    difficulties.append(fixture.get("team_a_difficulty", 3))
                    
        return sum(difficulties) / len(difficulties) if difficulties else 3.0
    
    def recommend_triple_captain(
        self,
        current_gameweek: int,
        squad_players: list[dict],
        chip_status: ChipStatus,
        horizon: int = 10
    ) -> Optional[ChipRecommendation]:
        """
        Recommend optimal gameweek for Triple Captain.
        
        Best used when:
        - Premium player has double gameweek
        - Premium player has very easy fixtures
        - Premium player is in excellent form
        """
        if not chip_status.triple_captain_available:
            return None
            
        best_gw = None
        best_score = 0.0
        best_player = None
        best_reason = ""
        
        # Look at upcoming gameweeks
        for gw in range(current_gameweek, current_gameweek + horizon):
            is_dgw = gw in self.DOUBLE_GAMEWEEKS
            
            for player in squad_players:
                player_xpts = player.get("ep_next", 0) or player.get("expected_points", 0)
                if not player_xpts:
                    continue
                    
                # Base score is expected points
                score = float(player_xpts)
                
                # Bonus for double gameweek
                if is_dgw:
                    score *= 1.8  # Almost double, accounting for rotation risk
                    
                # Bonus for premium players (higher price = more reliable)
                price = player.get("now_cost", 0) / 10
                if price >= 12.0:
                    score *= 1.2
                elif price >= 10.0:
                    score *= 1.1
                    
                # Check form
                form = float(player.get("form", 0) or 0)
                if form >= 7.0:
                    score *= 1.15
                    
                if score > best_score and score >= self.TRIPLE_CAPTAIN_MIN_XPT:
                    best_score = score
                    best_gw = gw
                    best_player = player
                    if is_dgw:
                        best_reason = f"Double Gameweek with high xPts ({player_xpts:.1f})"
                    else:
                        best_reason = f"Excellent fixture and form (xPts: {player_xpts:.1f})"
        
        if best_gw and best_player:
            return ChipRecommendation(
                chip=ChipType.TRIPLE_CAPTAIN,
                recommended_gameweek=best_gw,
                confidence=min(best_score / 20.0, 1.0),  # Normalize confidence
                reason=f"Triple Captain {best_player.get('web_name', 'Unknown')}: {best_reason}",
                expected_points_gain=best_score * 2 - best_score  # Extra points from TC
            )
            
        return None
    
    def recommend_bench_boost(
        self,
        current_gameweek: int,
        squad_players: list[dict],
        chip_status: ChipStatus,
        horizon: int = 10
    ) -> Optional[ChipRecommendation]:
        """
        Recommend optimal gameweek for Bench Boost.
        
        Best used when:
        - Double gameweek with many DGW players
        - Strong bench with good fixtures
        - All 15 players likely to play
        """
        if not chip_status.bench_boost_available:
            return None
            
        best_gw = None
        best_score = 0.0
        best_reason = ""
        
        for gw in range(current_gameweek, current_gameweek + horizon):
            is_dgw = gw in self.DOUBLE_GAMEWEEKS
            
            # Calculate potential bench points
            bench_xpts = 0.0
            dgw_players = 0
            
            # Assume last 4 players are bench (sorted by position)
            bench_players = squad_players[-4:] if len(squad_players) >= 15 else []
            
            for player in bench_players:
                player_xpts = float(player.get("ep_next", 0) or player.get("expected_points", 0) or 0)
                bench_xpts += player_xpts
                
                if is_dgw:
                    bench_xpts += player_xpts * 0.8  # Approximate second game
                    dgw_players += 1
            
            score = bench_xpts
            
            if is_dgw and dgw_players >= 2:
                score *= 1.3
                
            if score > best_score and score >= self.BENCH_BOOST_MIN_BENCH_XPT:
                best_score = score
                best_gw = gw
                if is_dgw:
                    best_reason = f"Double Gameweek with {dgw_players} DGW bench players"
                else:
                    best_reason = f"Strong bench with good fixtures (total xPts: {bench_xpts:.1f})"
        
        if best_gw:
            return ChipRecommendation(
                chip=ChipType.BENCH_BOOST,
                recommended_gameweek=best_gw,
                confidence=min(best_score / 25.0, 1.0),
                reason=best_reason,
                expected_points_gain=best_score
            )
            
        return None
    
    def recommend_free_hit(
        self,
        current_gameweek: int,
        chip_status: ChipStatus,
        horizon: int = 10
    ) -> Optional[ChipRecommendation]:
        """
        Recommend optimal gameweek for Free Hit.
        
        Best used when:
        - Blank gameweek (many teams not playing)
        - Your team has many players not playing
        - Double gameweek to maximize DGW players
        """
        if not chip_status.freehit_available:
            return None
            
        # Prioritize blank gameweeks
        upcoming_blanks = [gw for gw in self.BLANK_GAMEWEEKS 
                          if current_gameweek <= gw < current_gameweek + horizon]
        
        if upcoming_blanks:
            best_blank = min(upcoming_blanks)
            return ChipRecommendation(
                chip=ChipType.FREE_HIT,
                recommended_gameweek=best_blank,
                confidence=0.9,
                reason=f"Blank Gameweek - many teams without fixtures",
                expected_points_gain=20.0  # Estimated gain from having full team
            )
        
        # Otherwise, recommend for a double gameweek
        upcoming_doubles = [gw for gw in self.DOUBLE_GAMEWEEKS 
                           if current_gameweek <= gw < current_gameweek + horizon]
        
        if upcoming_doubles:
            best_double = min(upcoming_doubles)
            return ChipRecommendation(
                chip=ChipType.FREE_HIT,
                recommended_gameweek=best_double,
                confidence=0.7,
                reason=f"Double Gameweek - maximize DGW players for one week",
                expected_points_gain=15.0
            )
            
        return None
    
    def recommend_wildcard(
        self,
        current_gameweek: int,
        current_squad_value: float,
        squad_players: list[dict],
        chip_status: ChipStatus,
        horizon: int = 10
    ) -> Optional[ChipRecommendation]:
        """
        Recommend optimal gameweek for Wildcard.
        
        Best used when:
        - Team needs significant restructuring (4+ transfers needed)
        - Before a good run of fixtures
        - After international break with injury updates
        - Before a double gameweek to set up team
        """
        if not chip_status.wildcard_available:
            return None
            
        # Check if team needs restructuring
        # Calculate how many players have poor upcoming fixtures
        poor_fixture_players = 0
        injured_or_doubtful = 0
        
        for player in squad_players:
            # Check injury status
            status = player.get("status", "a")
            if status in ["i", "s", "u"]:  # injured, suspended, unavailable
                injured_or_doubtful += 1
                
            # Check fixture difficulty
            team_id = player.get("team")
            if team_id:
                difficulty = self.get_fixture_difficulty(team_id, current_gameweek, 5)
                if difficulty >= 4.0:  # Hard fixtures
                    poor_fixture_players += 1
        
        transfers_needed = injured_or_doubtful + (poor_fixture_players // 2)
        
        if transfers_needed >= 4:
            # Find best gameweek based on fixtures
            upcoming_doubles = [gw for gw in self.DOUBLE_GAMEWEEKS 
                               if current_gameweek <= gw < current_gameweek + horizon]
            
            if upcoming_doubles:
                # Wildcard 1-2 weeks before DGW to set up
                target_gw = max(current_gameweek, min(upcoming_doubles) - 2)
            else:
                target_gw = current_gameweek  # Use now
                
            return ChipRecommendation(
                chip=ChipType.WILDCARD,
                recommended_gameweek=target_gw,
                confidence=min(transfers_needed / 6.0, 1.0),
                reason=f"Team needs restructuring: {injured_or_doubtful} injured/doubtful, "
                       f"{poor_fixture_players} with poor fixtures",
                expected_points_gain=transfers_needed * 4.0  # Rough estimate of points saved
            )
            
        return None
    
    def get_all_recommendations(
        self,
        current_gameweek: int,
        squad_players: list[dict],
        chip_status: ChipStatus,
        squad_value: float = 100.0,
        horizon: int = 10
    ) -> list[ChipRecommendation]:
        """Get all chip recommendations sorted by confidence."""
        recommendations = []
        
        tc = self.recommend_triple_captain(current_gameweek, squad_players, chip_status, horizon)
        if tc:
            recommendations.append(tc)
            
        bb = self.recommend_bench_boost(current_gameweek, squad_players, chip_status, horizon)
        if bb:
            recommendations.append(bb)
            
        fh = self.recommend_free_hit(current_gameweek, chip_status, horizon)
        if fh:
            recommendations.append(fh)
            
        wc = self.recommend_wildcard(current_gameweek, squad_value, squad_players, chip_status, horizon)
        if wc:
            recommendations.append(wc)
            
        # Sort by confidence (highest first)
        recommendations.sort(key=lambda x: x.confidence, reverse=True)
        
        return recommendations
    
    def should_use_chip_this_week(
        self,
        current_gameweek: int,
        squad_players: list[dict],
        chip_status: ChipStatus,
        chip_type: ChipType
    ) -> tuple[bool, str]:
        """
        Determine if a specific chip should be used this gameweek.
        Returns (should_use, reason).
        """
        recommendations = self.get_all_recommendations(
            current_gameweek, squad_players, chip_status
        )
        
        for rec in recommendations:
            if rec.chip == chip_type and rec.recommended_gameweek == current_gameweek:
                if rec.confidence >= 0.7:
                    return True, rec.reason
                else:
                    return False, f"Recommended but confidence low ({rec.confidence:.0%}): {rec.reason}"
        
        return False, f"Not recommended for GW{current_gameweek}"

