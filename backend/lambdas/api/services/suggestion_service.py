"""
Suggestion Service - Provides smart optimization parameter suggestions
based on user's current team state and FPL data.
"""

import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class PlayerSuggestion:
    """Suggestion for a player action."""
    player_id: int
    name: str
    position: str
    club_id: int
    price: float
    action: str  # "keep", "sell", "captain_pick"
    reason: str
    priority: int  # 1 = highest priority


@dataclass
class OptimizationSuggestions:
    """Complete set of optimization suggestions."""
    budget: float
    free_transfers: int
    bank: float
    team_value: float
    
    # Player suggestions
    players_to_keep: List[PlayerSuggestion]
    players_to_sell: List[PlayerSuggestion]
    captain_picks: List[PlayerSuggestion]
    
    # Constraint suggestions
    suggested_horizon: int
    suggested_discount: float
    
    # Transfer strategy
    recommended_transfers: int
    max_hits_recommended: int
    transfer_urgency: str  # "none", "low", "medium", "high", "critical"
    
    # Chip suggestions
    chip_to_consider: Optional[str]
    chip_reason: Optional[str]
    
    # Overall assessment
    team_health_score: float  # 0-100
    summary: str


class SuggestionService:
    """
    Analyzes user's team and provides smart optimization suggestions.
    """
    
    POSITION_MAP = {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}
    
    def __init__(self):
        self._player_cache: Dict[int, Dict[str, Any]] = {}
        
    def set_player_cache(self, players: List[Dict[str, Any]]) -> None:
        """Set the player data cache."""
        self._player_cache = {p["id"]: p for p in players}
    
    def _get_player(self, player_id: int) -> Dict[str, Any]:
        """Get player from cache."""
        return self._player_cache.get(player_id, {"id": player_id})
    
    def _calculate_team_health(
        self,
        squad: List[Dict[str, Any]],
        fixtures: List[Dict[str, Any]],
        current_gw: int,
    ) -> float:
        """
        Calculate a team health score from 0-100.
        
        Factors:
        - Player availability (injuries, suspensions)
        - Form of players
        - Fixture difficulty
        - Value efficiency
        """
        if not squad:
            return 50.0
            
        total_score = 0.0
        max_score = len(squad) * 100
        
        for pick in squad:
            player_id = pick.get("element") or pick.get("player_id")
            player = self._get_player(player_id)
            
            player_score = 0.0
            
            # Availability (40 points max)
            status = player.get("status", "a")
            chance = player.get("chance_of_playing_next_round")
            
            if status == "a":
                player_score += 40
            elif status == "d":  # doubtful
                player_score += (chance or 50) / 100 * 40
            elif status == "i":  # injured
                player_score += 0
            elif status == "s":  # suspended
                player_score += 0
            elif status == "u":  # unavailable
                player_score += 0
            else:
                player_score += 30  # Unknown, assume mostly okay
            
            # Form (30 points max)
            form = float(player.get("form") or 0)
            player_score += min(form / 10, 1.0) * 30
            
            # Minutes (20 points max) - are they playing regularly?
            minutes = player.get("minutes") or 0
            gws_played = current_gw or 1
            avg_minutes = minutes / max(gws_played, 1)
            player_score += min(avg_minutes / 90, 1.0) * 20
            
            # Value efficiency (10 points max)
            price = (player.get("now_cost") or 50) / 10.0
            points = player.get("total_points") or 0
            points_per_million = points / max(price, 4.0)
            player_score += min(points_per_million / 15, 1.0) * 10
            
            total_score += player_score
        
        return (total_score / max_score) * 100 if max_score > 0 else 50.0
    
    def _identify_players_to_sell(
        self,
        squad: List[Dict[str, Any]],
        current_gw: int,
    ) -> List[PlayerSuggestion]:
        """Identify players that should be transferred out."""
        suggestions = []
        
        for pick in squad:
            player_id = pick.get("element") or pick.get("player_id")
            player = self._get_player(player_id)
            
            reasons = []
            priority = 5  # Lower = more urgent
            
            name = player.get("web_name", "Unknown")
            position = self.POSITION_MAP.get(player.get("element_type", 0), "UNK")
            price = (player.get("now_cost") or 50) / 10.0
            
            # Check injury/suspension
            status = player.get("status", "a")
            news = player.get("news", "")
            chance = player.get("chance_of_playing_next_round")
            
            if status == "i":
                reasons.append(f"Injured: {news or 'No details'}")
                priority = 1
            elif status == "s":
                reasons.append(f"Suspended")
                priority = 1
            elif status == "u":
                reasons.append(f"Unavailable: {news or 'No details'}")
                priority = 1
            elif status == "d" and chance is not None and chance < 50:
                reasons.append(f"Doubtful ({chance}% chance)")
                priority = 2
            
            # Check form
            form = float(player.get("form") or 0)
            if form < 2.0 and current_gw > 3:
                reasons.append(f"Poor form ({form:.1f})")
                priority = min(priority, 3)
            
            # Check minutes
            minutes = player.get("minutes") or 0
            if current_gw > 3 and minutes < current_gw * 45:  # Less than half games
                reasons.append(f"Limited minutes ({minutes} total)")
                priority = min(priority, 3)
            
            # Check value
            points = player.get("total_points") or 0
            if current_gw > 5 and price > 6.0:
                expected_points = price * 3 * current_gw / 38  # Rough expectation
                if points < expected_points * 0.5:
                    reasons.append(f"Underperforming for price")
                    priority = min(priority, 4)
            
            if reasons:
                suggestions.append(PlayerSuggestion(
                    player_id=player_id,
                    name=name,
                    position=position,
                    club_id=player.get("team", 0),
                    price=price,
                    action="sell",
                    reason="; ".join(reasons),
                    priority=priority,
                ))
        
        # Sort by priority (most urgent first)
        suggestions.sort(key=lambda x: x.priority)
        return suggestions
    
    def _identify_players_to_keep(
        self,
        squad: List[Dict[str, Any]],
        current_gw: int,
    ) -> List[PlayerSuggestion]:
        """Identify players that should definitely be kept."""
        suggestions = []
        
        for pick in squad:
            player_id = pick.get("element") or pick.get("player_id")
            player = self._get_player(player_id)
            
            reasons = []
            priority = 5
            
            name = player.get("web_name", "Unknown")
            position = self.POSITION_MAP.get(player.get("element_type", 0), "UNK")
            price = (player.get("now_cost") or 50) / 10.0
            
            # Check if available
            status = player.get("status", "a")
            if status != "a":
                continue
            
            # Check form
            form = float(player.get("form") or 0)
            if form >= 6.0:
                reasons.append(f"Excellent form ({form:.1f})")
                priority = 1
            elif form >= 4.5:
                reasons.append(f"Good form ({form:.1f})")
                priority = 2
            
            # Check points
            points = player.get("total_points") or 0
            if current_gw > 0:
                ppg = points / current_gw
                if ppg >= 6.0:
                    reasons.append(f"High PPG ({ppg:.1f})")
                    priority = min(priority, 2)
            
            # Check ownership for template players
            ownership = float(player.get("selected_by_percent") or 0)
            if ownership >= 30:
                reasons.append(f"Template ({ownership:.0f}% owned)")
                priority = min(priority, 3)
            
            # Premium players in form
            if price >= 10.0 and form >= 4.0:
                reasons.append(f"Premium asset performing")
                priority = min(priority, 2)
            
            if reasons:
                suggestions.append(PlayerSuggestion(
                    player_id=player_id,
                    name=name,
                    position=position,
                    club_id=player.get("team", 0),
                    price=price,
                    action="keep",
                    reason="; ".join(reasons),
                    priority=priority,
                ))
        
        suggestions.sort(key=lambda x: x.priority)
        return suggestions[:8]  # Top 8 to keep
    
    def _identify_captain_picks(
        self,
        squad: List[Dict[str, Any]],
    ) -> List[PlayerSuggestion]:
        """Identify best captain picks from the squad."""
        suggestions = []
        
        for pick in squad:
            player_id = pick.get("element") or pick.get("player_id")
            player = self._get_player(player_id)
            
            # Only consider available players
            status = player.get("status", "a")
            if status not in ("a", "d"):
                continue
            
            name = player.get("web_name", "Unknown")
            position = self.POSITION_MAP.get(player.get("element_type", 0), "UNK")
            price = (player.get("now_cost") or 50) / 10.0
            
            # Captain score based on multiple factors
            form = float(player.get("form") or 0)
            points = player.get("total_points") or 0
            
            # Higher score = better captain pick
            captain_score = form * 10 + points * 0.5 + price * 2
            
            # Prefer attacking players
            if position in ("MID", "FWD"):
                captain_score *= 1.2
            
            if captain_score > 50:  # Only suggest if reasonably good
                suggestions.append(PlayerSuggestion(
                    player_id=player_id,
                    name=name,
                    position=position,
                    club_id=player.get("team", 0),
                    price=price,
                    action="captain_pick",
                    reason=f"Form: {form:.1f}, Points: {points}",
                    priority=int(100 - captain_score),  # Lower priority = better
                ))
        
        suggestions.sort(key=lambda x: x.priority)
        return suggestions[:3]  # Top 3 captain picks
    
    def _calculate_transfer_urgency(
        self,
        players_to_sell: List[PlayerSuggestion],
        free_transfers: int,
    ) -> str:
        """Determine how urgent transfers are."""
        if not players_to_sell:
            return "none"
        
        high_priority = sum(1 for p in players_to_sell if p.priority <= 2)
        medium_priority = sum(1 for p in players_to_sell if p.priority <= 3)
        
        if high_priority >= 3:
            return "critical"
        elif high_priority >= 2:
            return "high"
        elif high_priority >= 1 or medium_priority >= 3:
            return "medium"
        elif players_to_sell:
            return "low"
        return "none"
    
    def generate_suggestions(
        self,
        squad: List[Dict[str, Any]],
        bank: float,
        team_value: float,
        free_transfers: int,
        fixtures: List[Dict[str, Any]],
        current_gw: int,
        chips_available: List[str],
    ) -> OptimizationSuggestions:
        """
        Generate comprehensive optimization suggestions.
        """
        # Analyze players
        players_to_sell = self._identify_players_to_sell(squad, current_gw)
        players_to_keep = self._identify_players_to_keep(squad, current_gw)
        captain_picks = self._identify_captain_picks(squad)
        
        # Calculate team health
        health_score = self._calculate_team_health(squad, fixtures, current_gw)
        
        # Determine transfer urgency
        urgency = self._calculate_transfer_urgency(players_to_sell, free_transfers)
        
        # Recommended transfers
        high_priority_sells = sum(1 for p in players_to_sell if p.priority <= 2)
        recommended_transfers = min(high_priority_sells, free_transfers + 2)
        
        # Max hits recommendation
        if urgency == "critical":
            max_hits = 2
        elif urgency == "high":
            max_hits = 1
        else:
            max_hits = 0
        
        # Horizon suggestion based on season timing
        if current_gw <= 10:
            suggested_horizon = 8  # Early season, plan ahead
        elif current_gw <= 30:
            suggested_horizon = 6  # Mid-season
        else:
            suggested_horizon = 4  # End of season, shorter horizon
        
        # Discount suggestion
        suggested_discount = 0.92  # Default
        
        # Chip suggestions
        chip_to_consider = None
        chip_reason = None
        
        if urgency == "critical" and "wildcard" in chips_available:
            chip_to_consider = "wildcard"
            chip_reason = f"Team has {high_priority_sells} critical issues to fix"
        elif urgency == "critical" and "freehit" in chips_available:
            chip_to_consider = "freehit"
            chip_reason = f"Consider Free Hit to navigate this week"
        
        # Build summary
        summary_parts = []
        if health_score >= 80:
            summary_parts.append("Your team is in excellent shape!")
        elif health_score >= 60:
            summary_parts.append("Your team is doing well with some minor issues.")
        elif health_score >= 40:
            summary_parts.append("Your team needs attention.")
        else:
            summary_parts.append("Your team urgently needs restructuring.")
        
        if players_to_sell:
            summary_parts.append(f"{len(players_to_sell)} player(s) should be considered for transfer.")
        
        if free_transfers > 1:
            summary_parts.append(f"You have {free_transfers} free transfers - don't waste them!")
        
        budget = team_value + bank
        
        return OptimizationSuggestions(
            budget=budget,
            free_transfers=free_transfers,
            bank=bank,
            team_value=team_value,
            players_to_keep=players_to_keep,
            players_to_sell=players_to_sell,
            captain_picks=captain_picks,
            suggested_horizon=suggested_horizon,
            suggested_discount=suggested_discount,
            recommended_transfers=recommended_transfers,
            max_hits_recommended=max_hits,
            transfer_urgency=urgency,
            chip_to_consider=chip_to_consider,
            chip_reason=chip_reason,
            team_health_score=health_score,
            summary=" ".join(summary_parts),
        )

