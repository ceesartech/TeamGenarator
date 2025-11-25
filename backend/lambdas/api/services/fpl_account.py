"""
FPL Account Service - Handles user team management and transfer operations.

This service provides a high-level interface for interacting with a user's
FPL account, including getting team state, proposing transfers, and applying
transfer plans with explicit confirmation.
"""

import logging
from typing import Optional, Dict, Any, List, Tuple
from dataclasses import dataclass
from enum import Enum

from .fpl_client import FPLClient, FPLClientError, FPLAuthError

logger = logging.getLogger(__name__)


class TransferStatus(str, Enum):
    """Status of a transfer operation."""
    SUCCESS = "success"
    DRY_RUN = "dry_run"
    VALIDATION_ERROR = "validation_error"
    AUTH_ERROR = "auth_error"
    API_ERROR = "api_error"


@dataclass
class TeamState:
    """Current state of a user's FPL team."""
    team_id: int
    manager_name: str
    team_name: str
    overall_points: int
    overall_rank: Optional[int]
    gameweek_points: Optional[int]
    bank: float  # In millions
    team_value: float  # In millions
    free_transfers: int
    active_chip: Optional[str]
    chips_available: List[str]
    current_squad: List[Dict[str, Any]]
    transfers_made_this_gw: int


@dataclass 
class TransferProposal:
    """A proposed set of transfers."""
    players_out: List[Dict[str, Any]]
    players_in: List[Dict[str, Any]]
    free_transfers_available: int
    free_transfers_used: int
    hits_taken: int
    points_cost: int
    cost_change: float  # Positive = spending, negative = saving
    new_bank: float
    valid: bool
    validation_errors: List[str]


@dataclass
class TransferResult:
    """Result of applying transfers."""
    status: TransferStatus
    message: str
    transfers_applied: Optional[List[Dict[str, Any]]] = None
    new_bank: Optional[float] = None
    new_free_transfers: Optional[int] = None
    error_details: Optional[str] = None


class FPLAccountService:
    """
    High-level service for managing FPL accounts.
    
    Provides safe abstractions for:
    - Getting current team state
    - Proposing and validating transfers
    - Applying transfers with dry-run support
    - Activating chips
    """
    
    POSITION_MAP = {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}
    
    def __init__(self, client: FPLClient):
        self.client = client
        self._player_cache: Dict[int, Dict[str, Any]] = {}
    
    async def _ensure_player_cache(self):
        """Load player data into cache if not already loaded."""
        if not self._player_cache:
            players = await self.client.get_all_players()
            self._player_cache = {p["id"]: p for p in players}
    
    def _get_player_info(self, player_id: int) -> Dict[str, Any]:
        """Get player info from cache."""
        return self._player_cache.get(player_id, {"id": player_id, "web_name": f"Unknown ({player_id})"})
    
    async def get_team_state(self, team_id: Optional[int] = None) -> TeamState:
        """
        Get the current state of a user's team.
        
        Args:
            team_id: FPL team ID (uses client default if not provided)
        
        Returns:
            TeamState object with complete team information
        """
        await self._ensure_player_cache()
        team_id = team_id or self.client.team_id
        
        if not team_id:
            raise FPLClientError("Team ID is required")
        
        # Get entry summary
        entry = await self.client.get_entry(team_id)
        
        # Get current team (requires auth for full data)
        try:
            my_team = await self.client.get_my_team(team_id)
            picks = my_team.get("picks", [])
            transfers_info = my_team.get("transfers", {})
            chips = my_team.get("chips", [])
        except FPLAuthError:
            # Fall back to public data
            current_gw = await self.client.get_current_gameweek()
            picks_data = await self.client.get_entry_picks(current_gw, team_id)
            picks = picks_data.get("picks", [])
            transfers_info = picks_data.get("entry_history", {})
            chips = []
        
        # Build squad with player details
        squad = []
        for pick in picks:
            player_id = pick["element"]
            player_info = self._get_player_info(player_id)
            squad.append({
                "player_id": player_id,
                "name": player_info.get("web_name", "Unknown"),
                "full_name": f"{player_info.get('first_name', '')} {player_info.get('second_name', '')}".strip(),
                "position": self.POSITION_MAP.get(player_info.get("element_type", 0), "UNK"),
                "club_id": player_info.get("team", 0),
                "price": player_info.get("now_cost", 0) / 10.0,
                "is_captain": pick.get("is_captain", False),
                "is_vice_captain": pick.get("is_vice_captain", False),
                "multiplier": pick.get("multiplier", 1),
                "position_in_team": pick.get("position", 0),
            })
        
        # Determine available chips
        available_chips = []
        used_chips = {c.get("name") for c in chips if c.get("event") is not None}
        all_chips = ["wildcard", "freehit", "bboost", "3xc"]
        for chip in all_chips:
            if chip not in used_chips:
                available_chips.append(chip)
        
        # Active chip this GW
        active_chip = None
        for c in chips:
            if c.get("event") == await self.client.get_current_gameweek():
                active_chip = c.get("name")
                break
        
        return TeamState(
            team_id=team_id,
            manager_name=f"{entry.get('player_first_name', '')} {entry.get('player_last_name', '')}".strip(),
            team_name=entry.get("name", "Unknown Team"),
            overall_points=entry.get("summary_overall_points", 0),
            overall_rank=entry.get("summary_overall_rank"),
            gameweek_points=entry.get("summary_event_points"),
            bank=transfers_info.get("bank", 0) / 10.0 if isinstance(transfers_info.get("bank"), int) else 0.0,
            team_value=entry.get("last_deadline_value", 1000) / 10.0,
            free_transfers=transfers_info.get("limit", 1) - transfers_info.get("made", 0) if isinstance(transfers_info, dict) else 1,
            active_chip=active_chip,
            chips_available=available_chips,
            current_squad=squad,
            transfers_made_this_gw=transfers_info.get("made", 0) if isinstance(transfers_info, dict) else 0,
        )
    
    async def propose_transfers(
        self,
        current_squad_ids: List[int],
        target_squad_ids: List[int],
        free_transfers: int = 1,
        transfer_cost: int = 4,
        bank: float = 0.0,
    ) -> TransferProposal:
        """
        Propose transfers to move from current squad to target squad.
        
        Args:
            current_squad_ids: List of current squad player IDs
            target_squad_ids: List of target squad player IDs
            free_transfers: Number of free transfers available
            transfer_cost: Points cost per extra transfer
            bank: Current money in bank
        
        Returns:
            TransferProposal with validation and cost analysis
        """
        await self._ensure_player_cache()
        
        current_set = set(current_squad_ids)
        target_set = set(target_squad_ids)
        
        out_ids = current_set - target_set
        in_ids = target_set - current_set
        
        # Get player details
        players_out = [self._get_player_info(pid) for pid in out_ids]
        players_in = [self._get_player_info(pid) for pid in in_ids]
        
        # Calculate costs
        transfer_count = max(len(out_ids), len(in_ids))
        free_used = min(transfer_count, free_transfers)
        hits = max(0, transfer_count - free_transfers)
        points_cost = hits * transfer_cost
        
        # Calculate money change
        out_value = sum(p.get("now_cost", 0) / 10.0 for p in players_out)
        in_cost = sum(p.get("now_cost", 0) / 10.0 for p in players_in)
        cost_change = in_cost - out_value
        new_bank = bank - cost_change
        
        # Validation
        errors = []
        if new_bank < 0:
            errors.append(f"Insufficient funds: need {abs(new_bank):.1f}m more")
        
        if len(target_set) != 15:
            errors.append(f"Invalid squad size: {len(target_set)} players (need 15)")
        
        # Check position constraints
        position_counts = {"GK": 0, "DEF": 0, "MID": 0, "FWD": 0}
        for pid in target_set:
            player = self._get_player_info(pid)
            pos = self.POSITION_MAP.get(player.get("element_type", 0), "UNK")
            if pos in position_counts:
                position_counts[pos] += 1
        
        required = {"GK": 2, "DEF": 5, "MID": 5, "FWD": 3}
        for pos, req in required.items():
            if position_counts[pos] != req:
                errors.append(f"Invalid {pos} count: {position_counts[pos]} (need {req})")
        
        # Check club constraint
        club_counts: Dict[int, int] = {}
        for pid in target_set:
            player = self._get_player_info(pid)
            club = player.get("team", 0)
            club_counts[club] = club_counts.get(club, 0) + 1
        
        for club, count in club_counts.items():
            if count > 3:
                errors.append(f"Too many players from club {club}: {count} (max 3)")
        
        return TransferProposal(
            players_out=[{
                "player_id": p["id"],
                "name": p.get("web_name", "Unknown"),
                "position": self.POSITION_MAP.get(p.get("element_type", 0), "UNK"),
                "price": p.get("now_cost", 0) / 10.0,
            } for p in players_out],
            players_in=[{
                "player_id": p["id"],
                "name": p.get("web_name", "Unknown"),
                "position": self.POSITION_MAP.get(p.get("element_type", 0), "UNK"),
                "price": p.get("now_cost", 0) / 10.0,
            } for p in players_in],
            free_transfers_available=free_transfers,
            free_transfers_used=free_used,
            hits_taken=hits,
            points_cost=points_cost,
            cost_change=cost_change,
            new_bank=new_bank,
            valid=len(errors) == 0,
            validation_errors=errors,
        )
    
    async def apply_transfers(
        self,
        players_out_ids: List[int],
        players_in_ids: List[int],
        chip: Optional[str] = None,
        dry_run: bool = True,
    ) -> TransferResult:
        """
        Apply transfers to the user's team.
        
        Args:
            players_out_ids: List of player IDs to transfer out
            players_in_ids: List of player IDs to transfer in
            chip: Optional chip to activate ("wildcard", "freehit", etc.)
            dry_run: If True, only validate without actually making transfers
        
        Returns:
            TransferResult with status and details
        """
        if len(players_out_ids) != len(players_in_ids):
            return TransferResult(
                status=TransferStatus.VALIDATION_ERROR,
                message="Number of players in must equal players out",
                error_details="Transfer count mismatch"
            )
        
        if len(players_out_ids) == 0:
            return TransferResult(
                status=TransferStatus.SUCCESS,
                message="No transfers to make"
            )
        
        # Build transfer list
        transfers = [
            {"element_in": in_id, "element_out": out_id}
            for in_id, out_id in zip(players_in_ids, players_out_ids)
        ]
        
        # Log the proposed transfers (sanitized)
        logger.info(f"Transfer proposal: {len(transfers)} transfers, chip={chip}, dry_run={dry_run}")
        
        if dry_run:
            return TransferResult(
                status=TransferStatus.DRY_RUN,
                message=f"Dry run: {len(transfers)} transfer(s) would be made",
                transfers_applied=transfers,
            )
        
        # Actually make the transfers
        try:
            if not self.client.is_authenticated():
                await self.client.authenticate()
            
            result = await self.client.make_transfers(transfers, chip=chip)
            
            return TransferResult(
                status=TransferStatus.SUCCESS,
                message=f"Successfully made {len(transfers)} transfer(s)",
                transfers_applied=transfers,
            )
            
        except FPLAuthError as e:
            logger.error(f"Authentication error during transfers: {e}")
            return TransferResult(
                status=TransferStatus.AUTH_ERROR,
                message="Authentication failed. Please check credentials.",
                error_details=str(e),
            )
        except FPLClientError as e:
            logger.error(f"API error during transfers: {e}")
            return TransferResult(
                status=TransferStatus.API_ERROR,
                message="Transfer failed. Please try again.",
                error_details=str(e),
            )
    
    async def validate_lineup(
        self,
        squad: List[Dict[str, Any]],
        starting_xi_ids: List[int],
        captain_id: int,
        vice_captain_id: int,
    ) -> Tuple[bool, List[str]]:
        """
        Validate a proposed lineup.
        
        Returns:
            Tuple of (is_valid, list of error messages)
        """
        errors = []
        
        if len(starting_xi_ids) != 11:
            errors.append(f"Starting XI must have 11 players, got {len(starting_xi_ids)}")
        
        squad_ids = {p["player_id"] for p in squad}
        starting_set = set(starting_xi_ids)
        
        if not starting_set.issubset(squad_ids):
            missing = starting_set - squad_ids
            errors.append(f"Starting XI contains players not in squad: {missing}")
        
        if captain_id not in squad_ids:
            errors.append(f"Captain {captain_id} not in squad")
        
        if vice_captain_id not in squad_ids:
            errors.append(f"Vice captain {vice_captain_id} not in squad")
        
        if captain_id == vice_captain_id:
            errors.append("Captain and vice captain must be different")
        
        if captain_id not in starting_set:
            errors.append("Captain must be in starting XI")
        
        if vice_captain_id not in starting_set:
            errors.append("Vice captain must be in starting XI")
        
        # Check formation constraints
        await self._ensure_player_cache()
        position_counts = {"GK": 0, "DEF": 0, "MID": 0, "FWD": 0}
        for pid in starting_xi_ids:
            player = self._get_player_info(pid)
            pos = self.POSITION_MAP.get(player.get("element_type", 0), "UNK")
            if pos in position_counts:
                position_counts[pos] += 1
        
        if position_counts["GK"] != 1:
            errors.append(f"Starting XI must have exactly 1 GK, got {position_counts['GK']}")
        if position_counts["DEF"] < 3:
            errors.append(f"Starting XI must have at least 3 DEF, got {position_counts['DEF']}")
        if position_counts["MID"] < 2:
            errors.append(f"Starting XI must have at least 2 MID, got {position_counts['MID']}")
        if position_counts["FWD"] < 1:
            errors.append(f"Starting XI must have at least 1 FWD, got {position_counts['FWD']}")
        
        return len(errors) == 0, errors

