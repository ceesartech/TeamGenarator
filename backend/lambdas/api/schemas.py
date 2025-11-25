"""
Pydantic schemas for API request/response validation.
"""

from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Dict, Any
from enum import Enum
from datetime import datetime


# ============ Enums ============

class PositionEnum(str, Enum):
    GK = "GK"
    DEF = "DEF"
    MID = "MID"
    FWD = "FWD"


class ChipType(str, Enum):
    WILDCARD = "wildcard"
    FREE_HIT = "freehit"
    BENCH_BOOST = "bboost"
    TRIPLE_CAPTAIN = "3xc"


# ============ Player Schemas ============

class PlayerBase(BaseModel):
    """Base player information."""
    player_id: int = Field(..., description="Unique player identifier")
    name: str = Field(..., description="Player name")
    web_name: Optional[str] = Field(None, description="Short display name")
    club_id: int = Field(..., description="Club identifier")
    club_name: Optional[str] = Field(None, description="Club name")
    position: PositionEnum = Field(..., description="Player position")
    price: float = Field(..., ge=3.0, le=20.0, description="Player price in millions")


class PlayerWithStats(PlayerBase):
    """Player with statistical data."""
    total_points: Optional[int] = Field(None, description="Total points this season")
    form: Optional[float] = Field(None, description="Recent form rating")
    selected_by_percent: Optional[float] = Field(None, description="Selection percentage")
    minutes: Optional[int] = Field(None, description="Total minutes played")
    goals_scored: Optional[int] = Field(None, description="Goals scored")
    assists: Optional[int] = Field(None, description="Assists")
    clean_sheets: Optional[int] = Field(None, description="Clean sheets")
    status: Optional[str] = Field(None, description="Availability status")
    news: Optional[str] = Field(None, description="News/injury info")
    chance_of_playing_next_round: Optional[int] = Field(None, description="Chance of playing (%)")


class PlayerWithPredictions(PlayerWithStats):
    """Player with xPts predictions."""
    expected_points: Optional[float] = Field(None, description="Expected points for next GW")
    expected_minutes: Optional[float] = Field(None, description="Expected minutes for next GW")
    ep_by_week: Optional[Dict[int, float]] = Field(None, description="Expected points by gameweek")


# ============ Squad & Team Schemas ============

class SquadPlayer(PlayerBase):
    """Player in a squad context."""
    is_captain: bool = Field(default=False, description="Is captain")
    is_vice_captain: bool = Field(default=False, description="Is vice captain")
    is_starter: bool = Field(default=True, description="In starting XI")
    bench_order: Optional[int] = Field(None, description="Bench order (1-4)")
    expected_points: Optional[float] = Field(None, description="Expected points")


class Squad(BaseModel):
    """Complete squad representation."""
    players: List[SquadPlayer] = Field(..., description="List of squad players")
    total_value: float = Field(..., description="Total squad value")
    bank: float = Field(default=0.0, description="Money in bank")
    expected_points: Optional[float] = Field(None, description="Total expected points")
    
    @field_validator('players')
    @classmethod
    def validate_squad_size(cls, v):
        if len(v) != 15:
            raise ValueError("Squad must contain exactly 15 players")
        return v


class TransferPlan(BaseModel):
    """Transfer plan between current and target squad."""
    players_out: List[PlayerBase] = Field(default_factory=list, description="Players to transfer out")
    players_in: List[PlayerBase] = Field(default_factory=list, description="Players to transfer in")
    transfer_count: int = Field(..., description="Number of transfers")
    free_transfers_used: int = Field(default=0, description="Free transfers used")
    hits_taken: int = Field(default=0, description="Number of hits taken")
    points_cost: int = Field(default=0, description="Total points cost")
    net_cost: float = Field(default=0.0, description="Net cost (positive = spending)")


# ============ Optimization Schemas ============

class OptimizeRequest(BaseModel):
    """Request body for optimization endpoint."""
    gameweek: int = Field(..., ge=1, le=38, description="Target gameweek")
    variant: str = Field(default="user_specified", description="Optimization variant name")
    budget: float = Field(default=100.0, ge=50.0, le=120.0, description="Budget constraint")
    horizon: int = Field(default=6, ge=1, le=10, description="Multi-week horizon")
    discount: float = Field(default=0.92, ge=0.5, le=1.0, description="Discount factor per week")
    max_per_club: int = Field(default=3, ge=1, le=5, description="Max players per club")
    
    # Position quotas
    positions_quota: Optional[Dict[str, int]] = Field(
        default=None,
        description="Position quotas (defaults to 2 GK, 5 DEF, 5 MID, 3 FWD)"
    )
    
    # Captain constraints
    captain_allowed_positions: Optional[List[PositionEnum]] = Field(
        default=None,
        description="Allowed captain positions"
    )
    
    # User constraints
    must_include_ids: Optional[List[int]] = Field(
        default=None,
        description="Player IDs that must be in squad"
    )
    must_exclude_ids: Optional[List[int]] = Field(
        default=None,
        description="Player IDs that must not be in squad"
    )
    force_names: Optional[List[str]] = Field(
        default=None,
        description="Player names to force include (partial match)"
    )
    
    # Current squad for transfer advice
    current_squad_ids: Optional[List[int]] = Field(
        default=None,
        description="Current squad player IDs for transfer calculation"
    )
    free_transfers: int = Field(default=1, ge=0, le=15, description="Available free transfers")
    transfer_cost: int = Field(default=4, ge=0, description="Point cost per extra transfer")
    
    # xPts source (optional, uses latest if not specified)
    xpts_s3: Optional[str] = Field(
        default=None,
        description="S3 URI for xPts parquet file"
    )
    
    # Flag for dry run (no persistence)
    suggest_only: bool = Field(
        default=False,
        description="If true, don't persist result to DynamoDB"
    )


class CaptaincyByWeek(BaseModel):
    """Captaincy selection per gameweek."""
    week: int = Field(..., description="Gameweek number")
    captain_id: int = Field(..., description="Captain player ID")
    captain_name: Optional[str] = Field(None, description="Captain name")


class OptimizeMeta(BaseModel):
    """Metadata about the optimization result."""
    objective_value: float = Field(..., description="Objective function value")
    weeks: List[int] = Field(..., description="Gameweeks included")
    discount: float = Field(..., description="Discount factor used")
    budget: float = Field(..., description="Budget constraint")
    max_per_club: int = Field(..., description="Max per club constraint")
    variant: Optional[str] = Field(None, description="Variant name")
    xpts_source: Optional[str] = Field(None, description="xPts data source")


class OptimizeResponse(BaseModel):
    """Response from optimization endpoint."""
    status: str = Field(..., description="Status: ok or error")
    stored: Optional[Dict[str, str]] = Field(None, description="DynamoDB key if persisted")
    result: Squad = Field(..., description="Optimized squad")
    captaincy: List[CaptaincyByWeek] = Field(..., description="Captain by week")
    meta: OptimizeMeta = Field(..., description="Optimization metadata")
    transfer_plan: Optional[TransferPlan] = Field(None, description="Transfer advice")
    error: Optional[str] = Field(None, description="Error message if failed")


# ============ Account Schemas ============

class AccountSummary(BaseModel):
    """FPL account summary."""
    team_id: int = Field(..., description="FPL team ID")
    manager_name: str = Field(..., description="Manager name")
    team_name: str = Field(..., description="Team name")
    overall_points: int = Field(..., description="Total points this season")
    overall_rank: Optional[int] = Field(None, description="Overall rank")
    gameweek_points: Optional[int] = Field(None, description="Current gameweek points")
    bank: float = Field(..., description="Money in bank")
    team_value: float = Field(..., description="Total team value")
    free_transfers: int = Field(..., description="Available free transfers")
    active_chip: Optional[ChipType] = Field(None, description="Active chip this GW")
    chips_available: List[ChipType] = Field(default_factory=list, description="Available chips")


class CurrentTeam(BaseModel):
    """Current FPL team state."""
    team_id: int = Field(..., description="FPL team ID")
    gameweek: int = Field(..., description="Current gameweek")
    squad: Squad = Field(..., description="Current squad")
    transfers_made: int = Field(default=0, description="Transfers made this GW")


class ApplyPlanRequest(BaseModel):
    """Request to apply a transfer plan."""
    transfer_plan: TransferPlan = Field(..., description="Transfer plan to apply")
    chip: Optional[ChipType] = Field(None, description="Chip to activate")
    dry_run: bool = Field(default=True, description="If true, only validate without applying")
    confirm_hits: bool = Field(default=False, description="Confirm accepting point hits")


class ApplyPlanResponse(BaseModel):
    """Response from apply plan endpoint."""
    status: str = Field(..., description="Status: success, dry_run, or error")
    message: str = Field(..., description="Human-readable status message")
    transfers_applied: Optional[List[Dict[str, Any]]] = Field(None, description="Applied transfers")
    new_bank: Optional[float] = Field(None, description="Bank after transfers")
    points_cost: Optional[int] = Field(None, description="Total points cost")
    error: Optional[str] = Field(None, description="Error if failed")


# ============ Metadata Schemas ============

class TeamInfo(BaseModel):
    """Premier League team information."""
    team_id: int = Field(..., description="Team ID")
    name: str = Field(..., description="Team name")
    short_name: str = Field(..., description="Short name (3 chars)")
    strength: Optional[int] = Field(None, description="Team strength rating")


class GameweekInfo(BaseModel):
    """Gameweek information."""
    id: int = Field(..., description="Gameweek number")
    name: str = Field(..., description="Gameweek name")
    deadline_time: datetime = Field(..., description="Deadline time")
    is_current: bool = Field(default=False, description="Is current gameweek")
    is_next: bool = Field(default=False, description="Is next gameweek")
    finished: bool = Field(default=False, description="Is gameweek finished")
    average_score: Optional[float] = Field(None, description="Average score")
    highest_score: Optional[int] = Field(None, description="Highest score")


class Metadata(BaseModel):
    """API metadata response."""
    current_gameweek: int = Field(..., description="Current gameweek number")
    next_gameweek: Optional[int] = Field(None, description="Next gameweek number")
    next_deadline: Optional[datetime] = Field(None, description="Next deadline")
    total_players: int = Field(..., description="Total players available")
    teams: List[TeamInfo] = Field(..., description="All Premier League teams")
    positions: List[str] = Field(default=["GK", "DEF", "MID", "FWD"], description="Valid positions")
    default_budget: float = Field(default=100.0, description="Default budget")
    default_horizon: int = Field(default=6, description="Default horizon")


# ============ Account Configuration Schemas ============

class AccountConfigRequest(BaseModel):
    """Request to configure FPL account credentials."""
    email: str = Field(..., description="FPL account email")
    password: str = Field(..., description="FPL account password")
    team_id: int = Field(..., gt=0, description="FPL team ID")


class AccountConfigResponse(BaseModel):
    """Response from account configuration."""
    status: str = Field(..., description="Status: success or error")
    session_token: str = Field(..., description="Session token for future requests")
    team_id: int = Field(..., description="Configured team ID")
    message: str = Field(..., description="Status message")


class AccountStatusResponse(BaseModel):
    """Response with account connection status."""
    configured: bool = Field(..., description="Whether account is configured")
    team_id: Optional[int] = Field(None, description="Team ID if configured")
    authenticated: bool = Field(default=False, description="Whether actively authenticated")
    last_sync: Optional[datetime] = Field(None, description="Last successful sync time")


# ============ Cookie-Based Authentication Schemas ============

class CookieAuthRequest(BaseModel):
    """Request to authenticate using browser cookies."""
    pl_profile: str = Field(
        ..., 
        description="The pl_profile cookie value from browser. "
                    "Get this from DevTools → Application → Cookies → fantasy.premierleague.com"
    )
    team_id: int = Field(..., gt=0, description="Your FPL team ID")
    csrftoken: Optional[str] = Field(
        None, 
        description="Optional csrftoken cookie value (improves compatibility)"
    )
    additional_cookies: Optional[Dict[str, str]] = Field(
        None,
        description="Any additional cookies from the FPL domain"
    )


class CookieAuthResponse(BaseModel):
    """Response from cookie-based authentication."""
    success: bool = Field(..., description="Whether authentication was successful")
    session_token: str = Field(..., description="Session token for future requests")
    team_id: int = Field(..., description="Configured team ID")
    user_id: Optional[int] = Field(None, description="FPL user ID extracted from cookie")
    message: str = Field(..., description="Status message")
    
    
class CookieInstructions(BaseModel):
    """Instructions for obtaining FPL cookies."""
    steps: List[str] = Field(..., description="Step-by-step instructions")
    required_cookies: List[str] = Field(..., description="List of required cookies")
    optional_cookies: List[str] = Field(..., description="List of optional cookies")
    notes: List[str] = Field(..., description="Important notes")


# ============ Chip Strategy Schemas ============

class ChipStatus(BaseModel):
    """Current status of available chips."""
    wildcard_available: bool = Field(default=True, description="Wildcard available")
    wildcard_used_gw: Optional[int] = Field(None, description="GW wildcard was used")
    freehit_available: bool = Field(default=True, description="Free Hit available")
    freehit_used_gw: Optional[int] = Field(None, description="GW Free Hit was used")
    triple_captain_available: bool = Field(default=True, description="Triple Captain available")
    triple_captain_used_gw: Optional[int] = Field(None, description="GW Triple Captain was used")
    bench_boost_available: bool = Field(default=True, description="Bench Boost available")
    bench_boost_used_gw: Optional[int] = Field(None, description="GW Bench Boost was used")


class ChipRecommendation(BaseModel):
    """Recommendation for chip usage."""
    chip: ChipType = Field(..., description="Chip type")
    recommended_gameweek: int = Field(..., description="Recommended GW to use")
    confidence: float = Field(..., ge=0, le=1, description="Confidence score 0-1")
    reason: str = Field(..., description="Reason for recommendation")
    expected_points_gain: float = Field(..., description="Expected points gained")


class ChipStrategyRequest(BaseModel):
    """Request for chip strategy recommendations."""
    current_gameweek: int = Field(..., ge=1, le=38, description="Current gameweek")
    horizon: int = Field(default=10, ge=1, le=20, description="Gameweeks to look ahead")
    chip_status: Optional[ChipStatus] = Field(None, description="Current chip availability")


class ChipStrategyResponse(BaseModel):
    """Response with chip strategy recommendations."""
    current_gameweek: int = Field(..., description="Current gameweek")
    recommendations: List[ChipRecommendation] = Field(..., description="Chip recommendations")
    blank_gameweeks: List[int] = Field(default_factory=list, description="Identified blank GWs")
    double_gameweeks: List[int] = Field(default_factory=list, description="Identified double GWs")


# ============ Extended Optimization with Chips ============

class OptimizeWithChipsRequest(OptimizeRequest):
    """Optimization request including chip considerations."""
    consider_chips: bool = Field(default=True, description="Include chip strategy in optimization")
    chip_status: Optional[ChipStatus] = Field(None, description="Current chip availability")
    active_chip: Optional[ChipType] = Field(None, description="Chip to activate for this optimization")


class OptimizeWithChipsResponse(OptimizeResponse):
    """Optimization response with chip recommendations."""
    chip_recommendation: Optional[ChipRecommendation] = Field(None, description="Recommended chip for this GW")
    all_chip_recommendations: List[ChipRecommendation] = Field(
        default_factory=list, 
        description="All chip recommendations for upcoming GWs"
    )


# ============ Scheduler Schemas ============

class ScheduleConfig(BaseModel):
    """Configuration for scheduled optimization."""
    enabled: bool = Field(default=True, description="Enable scheduled runs")
    hours_before_deadline: float = Field(
        default=2.0, 
        ge=0.5, 
        le=48, 
        description="Hours before deadline to run optimization"
    )
    auto_apply: bool = Field(default=False, description="Auto-apply recommended transfers")
    max_hits: int = Field(default=4, ge=0, le=16, description="Maximum hits to auto-apply")
    notify_email: Optional[str] = Field(None, description="Email for notifications")
    

class ScheduleStatus(BaseModel):
    """Status of scheduled optimization."""
    enabled: bool = Field(..., description="Whether scheduler is enabled")
    next_run: Optional[datetime] = Field(None, description="Next scheduled run time")
    last_run: Optional[datetime] = Field(None, description="Last run time")
    last_result: Optional[str] = Field(None, description="Last run result")
    next_deadline: Optional[datetime] = Field(None, description="Next GW deadline")


# ============ Smart Suggestions ============

class PlayerSuggestion(BaseModel):
    """Suggestion for a player action."""
    player_id: int = Field(..., description="Player ID")
    name: str = Field(..., description="Player name")
    position: str = Field(..., description="Player position")
    club_id: int = Field(..., description="Club ID")
    price: float = Field(..., description="Player price")
    action: str = Field(..., description="Suggested action: keep, sell, captain_pick")
    reason: str = Field(..., description="Reason for suggestion")
    priority: int = Field(..., description="Priority (1 = highest)")


class OptimizationSuggestions(BaseModel):
    """Complete optimization suggestions based on user's team."""
    budget: float = Field(..., description="Total budget (team value + bank)")
    free_transfers: int = Field(..., description="Available free transfers")
    bank: float = Field(..., description="Money in bank")
    team_value: float = Field(..., description="Current team value")
    
    players_to_keep: List[PlayerSuggestion] = Field(default_factory=list, description="Players to keep")
    players_to_sell: List[PlayerSuggestion] = Field(default_factory=list, description="Players to sell")
    captain_picks: List[PlayerSuggestion] = Field(default_factory=list, description="Captain recommendations")
    
    suggested_horizon: int = Field(..., description="Suggested optimization horizon")
    suggested_discount: float = Field(..., description="Suggested discount factor")
    
    recommended_transfers: int = Field(..., description="Recommended number of transfers")
    max_hits_recommended: int = Field(..., description="Maximum hits recommended")
    transfer_urgency: str = Field(..., description="Urgency: none, low, medium, high, critical")
    
    chip_to_consider: Optional[str] = Field(None, description="Chip to consider using")
    chip_reason: Optional[str] = Field(None, description="Reason for chip recommendation")
    
    team_health_score: float = Field(..., ge=0, le=100, description="Team health score 0-100")
    summary: str = Field(..., description="Overall summary")


# ============ Health Check ============

class HealthCheck(BaseModel):
    """Health check response."""
    status: str = Field(..., description="API status")
    version: str = Field(..., description="API version")
    environment: str = Field(..., description="Environment name")
    models_loaded: bool = Field(default=False, description="ML models loaded")
    database_connected: bool = Field(default=False, description="DynamoDB connected")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="Response timestamp")

