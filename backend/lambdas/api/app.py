"""
FastAPI Application for FPL Optimizer API.

This is the main entry point for the API Lambda. It provides endpoints for:
- Health checks and metadata
- Player data and predictions
- Squad optimization
- FPL account management and transfers
"""

import logging
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any, Tuple

from fastapi import FastAPI, HTTPException, Depends, Query, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from mangum import Mangum

from config import get_settings, Settings
from schemas import (
    HealthCheck,
    Metadata,
    TeamInfo,
    GameweekInfo,
    PlayerWithPredictions,
    OptimizeRequest,
    OptimizeResponse,
    OptimizeMeta,
    CaptaincyByWeek,
    Squad,
    SquadPlayer,
    TransferPlan,
    AccountSummary,
    CurrentTeam,
    ApplyPlanRequest,
    ApplyPlanResponse,
    PositionEnum,
    ChipType,
    AccountConfigRequest,
    AccountConfigResponse,
    AccountStatusResponse,
    ChipStatus,
    ChipRecommendation,
    ChipStrategyRequest,
    ChipStrategyResponse,
    OptimizeWithChipsRequest,
    OptimizeWithChipsResponse,
    ScheduleConfig,
    ScheduleStatus,
    PlayerSuggestion,
    OptimizationSuggestions,
)
from services.fpl_client import FPLClient, FPLClientError, FPLAuthError
from services.fpl_account import FPLAccountService, TransferStatus
from services.xpts_service import ExpectedPointsService
from services.chip_strategy import ChipStrategyService, ChipStatus as ChipStatusDomain
from services.account_store import account_store
from services.suggestion_service import SuggestionService

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Global service instances
fpl_client: Optional[FPLClient] = None
account_service: Optional[FPLAccountService] = None
xpts_service: Optional[ExpectedPointsService] = None
chip_strategy_service: Optional[ChipStrategyService] = None
suggestion_service: Optional[SuggestionService] = None

# Session-based FPL clients (for UI-configured accounts)
session_clients: Dict[str, FPLClient] = {}


def sort_squad_for_starting_xi(players: List[Any], get_position: callable, get_xpts: callable) -> Tuple[List[Any], List[Any]]:
    """
    Sort squad players into valid starting XI and bench.
    
    FPL Rules:
    - Starting XI: exactly 1 GK, 3-5 DEF, 2-5 MID, 1-3 FWD (total 11)
    - Bench: 4 players including 1 GK
    - Formation must be valid (DEF + MID + FWD = 10 outfield)
    
    Args:
        players: List of player objects
        get_position: Function to get position string from player
        get_xpts: Function to get expected points from player
    
    Returns:
        Tuple of (starters, bench) lists
    """
    # Group players by position
    by_position = {"GK": [], "DEF": [], "MID": [], "FWD": []}
    for p in players:
        pos = get_position(p)
        if pos in by_position:
            by_position[pos].append(p)
    
    # Sort each position by expected points (descending)
    for pos in by_position:
        by_position[pos].sort(key=lambda p: get_xpts(p) or 0, reverse=True)
    
    starters = []
    bench = []
    
    # GK: 1 starter (best), 1 bench
    if by_position["GK"]:
        starters.append(by_position["GK"][0])  # Best GK starts
        if len(by_position["GK"]) > 1:
            bench.append(by_position["GK"][1])  # Second GK on bench
    
    # Determine best formation from remaining 10 spots
    # Valid formations: 3-4-3, 3-5-2, 4-3-3, 4-4-2, 4-5-1, 5-3-2, 5-4-1
    # Minimum: 3 DEF, 2 MID, 1 FWD
    defs = by_position["DEF"]
    mids = by_position["MID"]
    fwds = by_position["FWD"]
    
    # Calculate best formation based on xPts
    formations = [
        (3, 4, 3), (3, 5, 2), (4, 3, 3), (4, 4, 2), (4, 5, 1), (5, 3, 2), (5, 4, 1)
    ]
    
    best_formation = None
    best_score = -1
    
    for d, m, f in formations:
        if len(defs) >= d and len(mids) >= m and len(fwds) >= f:
            # Calculate score for this formation
            score = (
                sum(get_xpts(p) or 0 for p in defs[:d]) +
                sum(get_xpts(p) or 0 for p in mids[:m]) +
                sum(get_xpts(p) or 0 for p in fwds[:f])
            )
            if score > best_score:
                best_score = score
                best_formation = (d, m, f)
    
    if not best_formation:
        # Fallback to 4-4-2 if no valid formation
        best_formation = (min(4, len(defs)), min(4, len(mids)), min(2, len(fwds)))
    
    d, m, f = best_formation
    
    # Add starters
    starters.extend(defs[:d])
    starters.extend(mids[:m])
    starters.extend(fwds[:f])
    
    # Add remaining to bench
    bench.extend(defs[d:])
    bench.extend(mids[m:])
    bench.extend(fwds[f:])
    
    # Sort bench by xPts (best first, for auto-sub priority)
    # But GK should typically be last on bench for FPL
    gk_on_bench = [p for p in bench if get_position(p) == "GK"]
    non_gk_bench = [p for p in bench if get_position(p) != "GK"]
    non_gk_bench.sort(key=lambda p: get_xpts(p) or 0, reverse=True)
    bench = non_gk_bench + gk_on_bench
    
    return starters, bench


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler for startup and shutdown."""
    global fpl_client, account_service, xpts_service, chip_strategy_service, suggestion_service
    
    settings = get_settings()
    logger.info(f"Starting FPL Optimizer API v{settings.app_version}")
    
    # Initialize FPL client (default, may be overridden by session)
    fpl_client = FPLClient(
        base_url=settings.fpl.base_url,
        email=settings.fpl.email,
        password=settings.fpl.password,
        team_id=settings.fpl.team_id,
    )
    
    # Initialize account service
    account_service = FPLAccountService(fpl_client)
    
    # Initialize xPts service with local model paths
    # Check common locations for local models
    import os
    local_model_path = None
    for path in [
        "./backend/models/xpts/latest/model.joblib",
        "./models/xpts/latest/model.joblib",
        "../models/xpts/latest/model.joblib",
    ]:
        if os.path.exists(path):
            local_model_path = path
            break
    
    xpts_service = ExpectedPointsService(
        models_bucket=settings.storage.models_bucket or None,
        models_prefix="models/xpts/latest/",
        local_model_path=local_model_path,
        auto_train=True,  # Auto-train if no model found
    )
    
    # Initialize chip strategy service
    chip_strategy_service = ChipStrategyService()
    
    # Initialize suggestion service
    suggestion_service = SuggestionService()
    
    # Try to load ML models
    try:
        model_loaded = xpts_service.load_model()
        if model_loaded:
            logger.info("ML models loaded successfully - using trained xPts model")
        else:
            logger.warning("ML models not loaded - will use FPL fallback predictions")
    except Exception as e:
        logger.warning(f"ML models not loaded (will use fallback): {e}")
    
    # Pre-load fixtures for chip strategy
    try:
        fixtures = await fpl_client.get_fixtures()
        chip_strategy_service.update_fixtures(fixtures)
        logger.info("Chip strategy service initialized with fixtures")
    except Exception as e:
        logger.warning(f"Could not pre-load fixtures for chip strategy: {e}")
    
    yield
    
    # Cleanup
    if fpl_client:
        await fpl_client.close()
    for client in session_clients.values():
        await client.close()
    logger.info("FPL Optimizer API shutdown complete")


# Create FastAPI app
app = FastAPI(
    title="FPL Optimizer API",
    description="Production-grade Fantasy Premier League Optimal Team Generator",
    version="1.0.0",
    lifespan=lifespan,
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_fpl_client() -> FPLClient:
    """Dependency to get FPL client."""
    if fpl_client is None:
        raise HTTPException(status_code=503, detail="FPL client not initialized")
    return fpl_client


def get_account_service() -> FPLAccountService:
    """Dependency to get account service."""
    if account_service is None:
        raise HTTPException(status_code=503, detail="Account service not initialized")
    return account_service


def get_xpts_service() -> ExpectedPointsService:
    """Dependency to get xPts service."""
    if xpts_service is None:
        raise HTTPException(status_code=503, detail="xPts service not initialized")
    return xpts_service


def get_session_token_from_request(
    session_token_query: Optional[str] = Query(None, alias="X-Session-Token"),
) -> Optional[str]:
    """Extract session token from request."""
    return session_token_query


def get_session_client(session_token: Optional[str] = Depends(get_session_token_from_request)) -> FPLClient:
    """Get FPL client for the session, falling back to default."""
    if session_token and session_token in session_clients:
        return session_clients[session_token]
    
    # If we have a session token but it's not in our clients, session is invalid
    if session_token and session_token not in session_clients:
        logger.warning(f"Invalid session token provided (session may have expired or server restarted)")
        raise HTTPException(
            status_code=401, 
            detail="Session expired. Please reconnect your FPL account in Settings."
        )
    
    if fpl_client is None:
        raise HTTPException(status_code=503, detail="FPL client not initialized")
    return fpl_client


def get_session_account_service(
    client: FPLClient = Depends(get_session_client)
) -> FPLAccountService:
    """Get account service for the session client."""
    return FPLAccountService(client)


# ============ Health & Metadata ============

@app.get("/health", response_model=HealthCheck, tags=["Health"])
async def health_check():
    """Check API health and readiness."""
    settings = get_settings()
    
    # Check database connectivity
    db_connected = False
    if settings.database.dynamodb_table:
        try:
            import boto3
            dynamodb = boto3.resource("dynamodb", region_name=settings.aws_region)
            table = dynamodb.Table(settings.database.dynamodb_table)
            table.table_status  # Will raise if not accessible
            db_connected = True
        except Exception as e:
            logger.warning(f"DynamoDB check failed: {e}")
    
    return HealthCheck(
        status="healthy",
        version=settings.app_version,
        environment=settings.environment,
        models_loaded=xpts_service.is_loaded() if xpts_service else False,
        database_connected=db_connected,
        timestamp=datetime.now(timezone.utc),
    )


@app.get("/api/v1/metadata", response_model=Metadata, tags=["Metadata"])
async def get_metadata(client: FPLClient = Depends(get_fpl_client)):
    """Get FPL metadata including teams, gameweeks, and defaults."""
    try:
        bootstrap = await client.get_bootstrap()
        
        # Get current and next gameweek
        current_gw = None
        next_gw = None
        next_deadline = None
        
        for event in bootstrap.get("events", []):
            if event.get("is_current"):
                current_gw = event["id"]
            if event.get("is_next"):
                next_gw = event["id"]
                next_deadline = datetime.fromisoformat(
                    event["deadline_time"].replace("Z", "+00:00")
                )
        
        # Map teams
        teams = [
            TeamInfo(
                team_id=t["id"],
                name=t["name"],
                short_name=t["short_name"],
                strength=t.get("strength"),
            )
            for t in bootstrap.get("teams", [])
        ]
        
        settings = get_settings()
        
        return Metadata(
            current_gameweek=current_gw or 1,
            next_gameweek=next_gw,
            next_deadline=next_deadline,
            total_players=len(bootstrap.get("elements", [])),
            teams=teams,
            positions=["GK", "DEF", "MID", "FWD"],
            default_budget=settings.default_budget,
            default_horizon=settings.default_horizon,
        )
        
    except FPLClientError as e:
        logger.error(f"Failed to fetch metadata: {e}")
        raise HTTPException(status_code=502, detail=f"FPL API error: {str(e)}")


# ============ Players & Predictions ============

@app.get("/api/v1/players", response_model=List[PlayerWithPredictions], tags=["Players"])
async def get_players(
    gameweek: Optional[int] = Query(None, ge=1, le=38, description="Target gameweek for predictions"),
    position: Optional[PositionEnum] = Query(None, description="Filter by position"),
    min_price: Optional[float] = Query(None, ge=3.0, description="Minimum price"),
    max_price: Optional[float] = Query(None, le=20.0, description="Maximum price"),
    search: Optional[str] = Query(None, description="Search by name"),
    limit: int = Query(100, ge=1, le=600, description="Max results"),
    client: FPLClient = Depends(get_fpl_client),
    xpts: ExpectedPointsService = Depends(get_xpts_service),
):
    """Get players with optional predictions and filtering."""
    try:
        bootstrap = await client.get_bootstrap()
        all_players = bootstrap.get("elements", [])
        teams = {t["id"]: t["short_name"] for t in bootstrap.get("teams", [])}
        
        # Get current gameweek if not specified
        if gameweek is None:
            gameweek = await client.get_current_gameweek()
        
        # Filter players
        filtered = []
        for p in all_players:
            # Position filter
            if position:
                pos_map = {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}
                if pos_map.get(p.get("element_type")) != position.value:
                    continue
            
            # Price filter
            price = p.get("now_cost", 50) / 10.0
            if min_price and price < min_price:
                continue
            if max_price and price > max_price:
                continue
            
            # Search filter
            if search:
                name = f"{p.get('first_name', '')} {p.get('second_name', '')} {p.get('web_name', '')}".lower()
                if search.lower() not in name:
                    continue
            
            filtered.append(p)
        
        # Sort by total points descending
        filtered.sort(key=lambda x: x.get("total_points", 0), reverse=True)
        filtered = filtered[:limit]
        
        # Get predictions
        fixtures = await client.get_fixtures(gameweek=gameweek)
        predictions = xpts.predict(filtered, gameweek, horizon=6, fixtures=fixtures)
        pred_map = {p.player_id: p for p in predictions}
        
        # Build response
        result = []
        pos_map = {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}
        
        for p in filtered:
            pred = pred_map.get(p["id"])
            result.append(PlayerWithPredictions(
                player_id=p["id"],
                name=f"{p.get('first_name', '')} {p.get('second_name', '')}".strip(),
                web_name=p.get("web_name"),
                club_id=p.get("team", 0),
                club_name=teams.get(p.get("team", 0)),
                position=PositionEnum(pos_map.get(p.get("element_type", 1), "MID")),
                price=p.get("now_cost", 50) / 10.0,
                total_points=p.get("total_points"),
                form=float(p.get("form", 0)) if p.get("form") else None,
                selected_by_percent=float(p.get("selected_by_percent", 0)),
                minutes=p.get("minutes"),
                goals_scored=p.get("goals_scored"),
                assists=p.get("assists"),
                clean_sheets=p.get("clean_sheets"),
                status=p.get("status"),
                news=p.get("news") if p.get("news") else None,
                chance_of_playing_next_round=p.get("chance_of_playing_next_round"),
                expected_points=pred.expected_points if pred else None,
                expected_minutes=pred.expected_minutes if pred else None,
                ep_by_week=pred.ep_by_week if pred else None,
            ))
        
        return result
        
    except FPLClientError as e:
        logger.error(f"Failed to fetch players: {e}")
        raise HTTPException(status_code=502, detail=f"FPL API error: {str(e)}")


@app.get("/api/v1/xpts", tags=["Predictions"])
async def get_xpts(
    gameweek: int = Query(..., ge=1, le=38, description="Target gameweek"),
    horizon: int = Query(1, ge=1, le=10, description="Prediction horizon"),
    client: FPLClient = Depends(get_fpl_client),
    xpts: ExpectedPointsService = Depends(get_xpts_service),
):
    """Get expected points predictions for all players."""
    try:
        players = await client.get_all_players()
        fixtures = await client.get_fixtures(gameweek=gameweek)
        predictions = xpts.predict(players, gameweek, horizon=horizon, fixtures=fixtures)
        
        return {
            "gameweek": gameweek,
            "horizon": horizon,
            "predictions": [
                {
                    "player_id": p.player_id,
                    "name": p.name,
                    "position": p.position,
                    "club_id": p.club_id,
                    "price": p.price,
                    "expected_points": p.expected_points,
                    "ep_by_week": p.ep_by_week,
                }
                for p in predictions
            ],
        }
        
    except Exception as e:
        logger.error(f"xPts prediction failed: {e}")
        raise HTTPException(status_code=500, detail=f"Prediction error: {str(e)}")


# ============ Optimization ============

@app.post("/api/v1/optimize", response_model=OptimizeResponse, tags=["Optimization"])
async def optimize_squad(
    request: OptimizeRequest,
    client: FPLClient = Depends(get_fpl_client),
    xpts: ExpectedPointsService = Depends(get_xpts_service),
):
    """
    Optimize squad selection using ILP solver.
    
    Returns the optimal 15-player squad with captain selection per gameweek.
    """
    try:
        # Import optimizer modules
        from fpl_opt.config import OptimizerConfig
        from fpl_opt.optimizer import SquadOptimizer
        from fpl_opt.domain import Player
        from fpl_opt.positions import Position
        from fpl_opt.advice import TransferAdvisor
        
        # Get predictions
        if request.xpts_s3:
            predictions = xpts.predict_from_parquet(request.xpts_s3)
        else:
            players = await client.get_all_players()
            fixtures = await client.get_fixtures(gameweek=request.gameweek)
            predictions = xpts.predict(players, request.gameweek, horizon=request.horizon, fixtures=fixtures)
        
        # Convert to domain objects
        domain_players = []
        for pred in predictions:
            ep_by_week = pred.ep_by_week or {1: pred.expected_points}
            domain_players.append(Player(
                player_id=pred.player_id,
                name=pred.name,
                club_id=pred.club_id,
                position=Position.from_any(pred.position),
                price=pred.price,
                ep_by_week=ep_by_week,
            ))
        
        # Build config
        positions_quota = request.positions_quota or {"GK": 2, "DEF": 5, "MID": 5, "FWD": 3}
        captain_positions = None
        if request.captain_allowed_positions:
            captain_positions = [p.value for p in request.captain_allowed_positions]
        
        config = OptimizerConfig(
            budget=request.budget,
            max_per_club=request.max_per_club,
            horizon=request.horizon,
            discount=request.discount,
            positions_quota=positions_quota,
            captain_allowed_positions=captain_positions,
            must_include_ids=request.must_include_ids,
            must_exclude_ids=request.must_exclude_ids,
            force_names=request.force_names,
        )
        
        # Run optimization
        optimizer = SquadOptimizer(domain_players, config)
        result = optimizer.optimize()
        
        # Build response with proper starting XI sorting
        pred_map = {p.player_id: p for p in predictions}
        
        # Sort squad into valid starting XI (1 GK, valid formation) and bench
        starters, bench = sort_squad_for_starting_xi(
            players=result.squad.players,
            get_position=lambda p: p.position.value,
            get_xpts=lambda p: pred_map.get(p.player_id).expected_points if pred_map.get(p.player_id) else 0,
        )
        
        squad_players = []
        
        # Add starters
        for player in starters:
            pred = pred_map.get(player.player_id)
            is_captain = player.player_id in result.squad.captain_by_week.values()
            
            squad_players.append(SquadPlayer(
                player_id=player.player_id,
                name=player.name,
                web_name=player.name,
                club_id=player.club_id,
                position=PositionEnum(player.position.value),
                price=player.price,
                is_captain=is_captain,
                is_vice_captain=False,
                is_starter=True,
                bench_order=None,
                expected_points=pred.expected_points if pred else None,
            ))
        
        # Add bench players
        for i, player in enumerate(bench):
            pred = pred_map.get(player.player_id)
            is_captain = player.player_id in result.squad.captain_by_week.values()
            
            squad_players.append(SquadPlayer(
                player_id=player.player_id,
                name=player.name,
                web_name=player.name,
                club_id=player.club_id,
                position=PositionEnum(player.position.value),
                price=player.price,
                is_captain=is_captain,
                is_vice_captain=False,
                is_starter=False,
                bench_order=i + 1,
                expected_points=pred.expected_points if pred else None,
            ))
        
        # Build captaincy list
        captaincy = []
        for week, cap_id in result.squad.captain_by_week.items():
            cap_player = next((p for p in result.squad.players if p.player_id == cap_id), None)
            captaincy.append(CaptaincyByWeek(
                week=week,
                captain_id=cap_id,
                captain_name=cap_player.name if cap_player else None,
            ))
        
        # Calculate transfer advice if current squad provided
        transfer_plan = None
        if request.current_squad_ids:
            advice = TransferAdvisor.suggest(
                current_ids=request.current_squad_ids,
                optimal_ids=result.squad.get_ids(),
                free_transfers=request.free_transfers,
                hit_cost=request.transfer_cost,
            )
            
            # Get player details for transfers
            out_ids = set(request.current_squad_ids) - set(result.squad.get_ids())
            in_ids = set(result.squad.get_ids()) - set(request.current_squad_ids)
            
            players_out = [
                {"player_id": pid, "name": pred_map.get(pid, {}).name if pred_map.get(pid) else str(pid)}
                for pid in out_ids
            ]
            players_in = [
                {"player_id": pid, "name": pred_map.get(pid).name if pred_map.get(pid) else str(pid)}
                for pid in in_ids
            ]
            
            transfer_plan = TransferPlan(
                players_out=[SquadPlayer(
                    player_id=p["player_id"],
                    name=p["name"],
                    club_id=0,
                    position=PositionEnum.MID,
                    price=0,
                ) for p in players_out],
                players_in=[SquadPlayer(
                    player_id=p["player_id"],
                    name=p["name"],
                    club_id=0,
                    position=PositionEnum.MID,
                    price=0,
                ) for p in players_in],
                transfer_count=len(advice["in"]),
                free_transfers_used=min(len(advice["in"]), request.free_transfers),
                hits_taken=advice["hits"],
                points_cost=advice["points_penalty"],
            )
        
        # Persist to DynamoDB if not suggest_only
        stored = None
        if not request.suggest_only:
            settings = get_settings()
            if settings.database.dynamodb_table:
                try:
                    import boto3
                    from decimal import Decimal
                    
                    dynamodb = boto3.resource("dynamodb", region_name=settings.aws_region)
                    table = dynamodb.Table(settings.database.dynamodb_table)
                    
                    pk = f"GW#{request.gameweek}"
                    sk = f"variant#{request.variant}"
                    
                    item = {
                        "pk": pk,
                        "sk": sk,
                        "created_at": datetime.now(timezone.utc).isoformat(),
                        "meta": {
                            "objective": Decimal(str(result.objective_value)),
                            "discount": Decimal(str(request.discount)),
                            "budget": Decimal(str(request.budget)),
                            "horizon": request.horizon,
                        },
                        "players": [
                            {
                                "player_id": p.player_id,
                                "name": p.name,
                                "position": p.position.value,
                                "price": Decimal(str(p.price)),
                            }
                            for p in result.squad.players
                        ],
                        "captaincy": {str(k): v for k, v in result.squad.captain_by_week.items()},
                    }
                    
                    table.put_item(Item=item)
                    stored = {"pk": pk, "sk": sk}
                    logger.info(f"Stored optimization result: {pk}/{sk}")
                    
                except Exception as e:
                    logger.error(f"Failed to persist result: {e}")
        
        return OptimizeResponse(
            status="ok",
            stored=stored,
            result=Squad(
                players=squad_players,
                total_value=sum(p.price for p in squad_players),
                expected_points=result.objective_value,
            ),
            captaincy=captaincy,
            meta=OptimizeMeta(
                objective_value=result.objective_value,
                weeks=result.meta.get("weeks", [request.gameweek]),
                discount=result.meta.get("discount", request.discount),
                budget=result.meta.get("budget", request.budget),
                max_per_club=result.meta.get("max_per_club", request.max_per_club),
                variant=request.variant,
            ),
            transfer_plan=transfer_plan,
        )
        
    except Exception as e:
        logger.error(f"Optimization failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Optimization failed: {str(e)}")


@app.get("/api/v1/squad", tags=["Optimization"])
async def get_squad(
    gameweek: int = Query(..., ge=1, le=38),
    variant: str = Query("user_specified"),
):
    """Retrieve a previously saved optimization result."""
    settings = get_settings()
    
    if not settings.database.dynamodb_table:
        raise HTTPException(status_code=503, detail="Database not configured")
    
    try:
        import boto3
        dynamodb = boto3.resource("dynamodb", region_name=settings.aws_region)
        table = dynamodb.Table(settings.database.dynamodb_table)
        
        response = table.get_item(
            Key={"pk": f"GW#{gameweek}", "sk": f"variant#{variant}"}
        )
        
        if "Item" not in response:
            raise HTTPException(status_code=404, detail="Squad not found")
        
        return response["Item"]
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to fetch squad: {e}")
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@app.get("/api/v1/explain", tags=["Optimization"])
async def explain_squad(
    gameweek: int = Query(..., ge=1, le=38),
    variant: str = Query("user_specified"),
):
    """Get explanation of captaincy and optimization decisions."""
    settings = get_settings()
    
    if not settings.database.dynamodb_table:
        raise HTTPException(status_code=503, detail="Database not configured")
    
    try:
        import boto3
        dynamodb = boto3.resource("dynamodb", region_name=settings.aws_region)
        table = dynamodb.Table(settings.database.dynamodb_table)
        
        response = table.get_item(
            Key={"pk": f"GW#{gameweek}", "sk": f"variant#{variant}"}
        )
        
        if "Item" not in response:
            raise HTTPException(status_code=404, detail="Squad not found")
        
        item = response["Item"]
        
        return {
            "gameweek": gameweek,
            "variant": variant,
            "captaincy": item.get("captaincy", {}),
            "meta": item.get("meta", {}),
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to fetch explanation: {e}")
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


# ============ Account Management ============

@app.get("/api/v1/account/summary", response_model=AccountSummary, tags=["Account"])
async def get_account_summary(
    team_id: Optional[int] = Query(None, description="FPL team ID"),
    session_token: Optional[str] = Depends(get_session_token_from_request),
    service: FPLAccountService = Depends(get_session_account_service),
):
    """Get summary of user's FPL account."""
    try:
        # Get team_id from session if not provided
        if not team_id and session_token:
            creds = account_store.get_credentials(session_token)
            if creds:
                team_id = creds.team_id
        
        if not team_id:
            raise HTTPException(status_code=400, detail="Team ID required. Connect your account in Settings or provide team_id parameter.")
        
        state = await service.get_team_state(team_id)
        
        return AccountSummary(
            team_id=state.team_id,
            manager_name=state.manager_name,
            team_name=state.team_name,
            overall_points=state.overall_points,
            overall_rank=state.overall_rank,
            gameweek_points=state.gameweek_points,
            bank=state.bank,
            team_value=state.team_value,
            free_transfers=state.free_transfers,
            active_chip=state.active_chip,
            chips_available=state.chips_available,
        )
        
    except HTTPException:
        raise
    except FPLClientError as e:
        logger.error(f"Failed to get account summary: {e}")
        raise HTTPException(status_code=502, detail=f"FPL API error: {str(e)}")


@app.get("/api/v1/account/team", response_model=CurrentTeam, tags=["Account"])
async def get_current_team(
    team_id: Optional[int] = Query(None, description="FPL team ID"),
    session_token: Optional[str] = Depends(get_session_token_from_request),
    service: FPLAccountService = Depends(get_session_account_service),
    client: FPLClient = Depends(get_session_client),
):
    """Get current team squad."""
    try:
        # Get team_id from session if not provided
        if not team_id and session_token:
            creds = account_store.get_credentials(session_token)
            if creds:
                team_id = creds.team_id
        
        if not team_id:
            raise HTTPException(status_code=400, detail="Team ID required. Connect your account in Settings or provide team_id parameter.")
        
        state = await service.get_team_state(team_id)
        current_gw = await client.get_current_gameweek()
        
        squad_players = []
        for p in state.current_squad:
            squad_players.append(SquadPlayer(
                player_id=p["player_id"],
                name=p["name"],
                club_id=p["club_id"],
                position=PositionEnum(p["position"]),
                price=p["price"],
                is_captain=p.get("is_captain", False),
                is_vice_captain=p.get("is_vice_captain", False),
                is_starter=p.get("position_in_team", 0) <= 11,
                bench_order=p.get("position_in_team", 0) - 11 if p.get("position_in_team", 0) > 11 else None,
            ))
        
        return CurrentTeam(
            team_id=state.team_id,
            gameweek=current_gw,
            squad=Squad(
                players=squad_players,
                total_value=state.team_value,
                bank=state.bank,
            ),
            transfers_made=state.transfers_made_this_gw,
        )
        
    except HTTPException:
        raise
    except FPLClientError as e:
        logger.error(f"Failed to get current team: {e}")
        raise HTTPException(status_code=502, detail=f"FPL API error: {str(e)}")


@app.post("/api/v1/account/apply-plan", response_model=ApplyPlanResponse, tags=["Account"])
async def apply_transfer_plan(
    request: ApplyPlanRequest,
    session_token: Optional[str] = Depends(get_session_token_from_request),
    service: FPLAccountService = Depends(get_session_account_service),
):
    """
    Apply a transfer plan to the user's team.
    
    By default runs in dry-run mode. Set dry_run=false to actually make transfers.
    Uses the 'fpl' Python package for better authentication handling.
    """
    # Check if account is connected for non-dry-run
    if not request.dry_run and not session_token:
        raise HTTPException(
            status_code=401, 
            detail="Account connection required to apply transfers. Connect your account in Settings."
        )
    
    try:
        # Extract transfer IDs
        players_out_ids = [p.player_id for p in request.transfer_plan.players_out]
        players_in_ids = [p.player_id for p in request.transfer_plan.players_in]
        
        # Validate hits if not dry run
        if not request.dry_run and request.transfer_plan.hits_taken > 0:
            if not request.confirm_hits:
                return ApplyPlanResponse(
                    status="error",
                    message=f"This plan requires {request.transfer_plan.hits_taken} hit(s) ({request.transfer_plan.points_cost} points). Set confirm_hits=true to proceed.",
                    points_cost=request.transfer_plan.points_cost,
                )
        
        # For dry run, just validate
        if request.dry_run:
            return ApplyPlanResponse(
                status="dry_run",
                message=f"Dry run: {len(players_out_ids)} transfer(s) would be made",
                transfers_applied=[
                    {"element_in": in_id, "element_out": out_id}
                    for in_id, out_id in zip(players_in_ids, players_out_ids)
                ],
            )
        
        # For actual transfers, try using the fpl package
        creds = account_store.get_credentials(session_token) if session_token else None
        if not creds:
            raise HTTPException(status_code=401, detail="Session expired. Please reconnect your account.")
        
        # Use the fpl package for transfers
        from services.fpl_package_client import make_fpl_transfers
        
        # Determine chip to use
        wildcard = request.chip and request.chip.value == "wildcard"
        free_hit = request.chip and request.chip.value == "freehit"
        
        result = await make_fpl_transfers(
            email=creds.email,
            password=creds.password,
            team_id=creds.team_id,
            players_out=players_out_ids,
            players_in=players_in_ids,
            max_hit=60,  # Allow any hits (user already confirmed)
            wildcard=wildcard,
            free_hit=free_hit,
        )
        
        if result.success:
            return ApplyPlanResponse(
                status="success",
                message=result.message,
                transfers_applied=[
                    {"element_in": in_id, "element_out": out_id}
                    for in_id, out_id in zip(players_in_ids, players_out_ids)
                ],
                points_cost=request.transfer_plan.points_cost,
            )
        else:
            return ApplyPlanResponse(
                status="error",
                message=result.message,
                error=result.error,
            )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to apply transfer plan: {e}")
        raise HTTPException(status_code=500, detail=f"Transfer failed: {str(e)}")


# ============ Smart Suggestions ============

@app.get("/api/v1/suggestions", response_model=OptimizationSuggestions, tags=["Suggestions"])
async def get_optimization_suggestions(
    session_token: Optional[str] = Depends(get_session_token_from_request),
    client: FPLClient = Depends(get_session_client),
    service: FPLAccountService = Depends(get_session_account_service),
):
    """
    Get smart optimization suggestions based on your current team.
    
    Analyzes your team and provides:
    - Suggested budget and transfer count
    - Players to keep and sell
    - Captain picks
    - Chip recommendations
    - Overall team health score
    """
    try:
        # Get team_id from session
        team_id = None
        if session_token:
            creds = account_store.get_credentials(session_token)
            if creds:
                team_id = creds.team_id
        
        if not team_id and client.team_id:
            team_id = client.team_id
        
        if not team_id:
            raise HTTPException(
                status_code=400, 
                detail="Team ID required. Connect your account in Settings."
            )
        
        # Get team state
        state = await service.get_team_state(team_id)
        
        # Get current gameweek
        current_gw = await client.get_current_gameweek()
        
        # Get fixtures
        fixtures = await client.get_fixtures()
        
        # Get all players to populate the cache
        all_players = await client.get_all_players()
        suggestion_service.set_player_cache(all_players)
        
        # Generate suggestions
        suggestions = suggestion_service.generate_suggestions(
            squad=state.current_squad,
            bank=state.bank,
            team_value=state.team_value,
            free_transfers=state.free_transfers,
            fixtures=fixtures,
            current_gw=current_gw,
            chips_available=state.chips_available,
        )
        
        # Convert to response model
        return OptimizationSuggestions(
            budget=suggestions.budget,
            free_transfers=suggestions.free_transfers,
            bank=suggestions.bank,
            team_value=suggestions.team_value,
            players_to_keep=[
                PlayerSuggestion(
                    player_id=p.player_id,
                    name=p.name,
                    position=p.position,
                    club_id=p.club_id,
                    price=p.price,
                    action=p.action,
                    reason=p.reason,
                    priority=p.priority,
                ) for p in suggestions.players_to_keep
            ],
            players_to_sell=[
                PlayerSuggestion(
                    player_id=p.player_id,
                    name=p.name,
                    position=p.position,
                    club_id=p.club_id,
                    price=p.price,
                    action=p.action,
                    reason=p.reason,
                    priority=p.priority,
                ) for p in suggestions.players_to_sell
            ],
            captain_picks=[
                PlayerSuggestion(
                    player_id=p.player_id,
                    name=p.name,
                    position=p.position,
                    club_id=p.club_id,
                    price=p.price,
                    action=p.action,
                    reason=p.reason,
                    priority=p.priority,
                ) for p in suggestions.captain_picks
            ],
            suggested_horizon=suggestions.suggested_horizon,
            suggested_discount=suggestions.suggested_discount,
            recommended_transfers=suggestions.recommended_transfers,
            max_hits_recommended=suggestions.max_hits_recommended,
            transfer_urgency=suggestions.transfer_urgency,
            chip_to_consider=suggestions.chip_to_consider,
            chip_reason=suggestions.chip_reason,
            team_health_score=suggestions.team_health_score,
            summary=suggestions.summary,
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to generate suggestions: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to generate suggestions: {str(e)}")


# ============ Debug Endpoint ============

@app.get("/api/v1/debug/session-info", tags=["Debug"])
async def debug_session_info(
    session_token: Optional[str] = Query(None, alias="X-Session-Token"),
):
    """Debug endpoint to check session state."""
    info = {
        "session_token_provided": session_token is not None,
        "session_token_prefix": session_token[:10] + "..." if session_token else None,
        "session_in_clients": session_token in session_clients if session_token else False,
        "total_active_sessions": len(session_clients),
        "credentials_stored": False,
        "team_id": None,
    }
    
    if session_token:
        creds = account_store.get_credentials(session_token)
        if creds:
            info["credentials_stored"] = True
            info["team_id"] = creds.team_id
            info["email_prefix"] = creds.email[:5] + "..." if creds.email else None
    
    return info


@app.get("/api/v1/debug/team/{team_id}", tags=["Debug"])
async def debug_team_info(team_id: int):
    """Debug endpoint to fetch team info directly (no auth required for public data)."""
    client = FPLClient(team_id=team_id)
    try:
        entry = await client.get_entry(team_id)
        current_gw = await client.get_current_gameweek()
        picks_data = await client.get_entry_picks(current_gw, team_id)
        
        return {
            "team_id": team_id,
            "team_name": entry.get("name"),
            "manager": f"{entry.get('player_first_name', '')} {entry.get('player_last_name', '')}".strip(),
            "overall_points": entry.get("summary_overall_points"),
            "overall_rank": entry.get("summary_overall_rank"),
            "current_gameweek": current_gw,
            "squad_size": len(picks_data.get("picks", [])),
            "squad_ids": [p["element"] for p in picks_data.get("picks", [])],
        }
    except Exception as e:
        return {"error": str(e), "team_id": team_id}
    finally:
        await client.close()


# ============ Account Configuration ============

@app.post("/api/v1/account/configure", response_model=AccountConfigResponse, tags=["Account"])
async def configure_account(request: AccountConfigRequest):
    """
    Configure FPL account credentials via the UI.
    
    This stores credentials in the session and returns a session token.
    Use this token in the X-Session-Token header for authenticated requests.
    
    Note: Even if authentication fails, the team_id is stored and can be used
    for public API access (viewing team, optimization, etc.)
    """
    global session_clients
    
    try:
        # Store credentials and get session token
        session_token = account_store.store_credentials(
            email=request.email,
            password=request.password,
            team_id=request.team_id,
        )
        
        # Create a new FPL client for this session (with team_id for public API access)
        settings = get_settings()
        client = FPLClient(
            base_url=settings.fpl.base_url,
            email=request.email,
            password=request.password,
            team_id=request.team_id,
        )
        session_clients[session_token] = client
        
        # Try authentication but don't fail if it doesn't work
        auth_status = "not_authenticated"
        auth_message = ""
        try:
            await client.authenticate()
            auth_status = "authenticated"
            logger.info(f"Successfully authenticated team {request.team_id}")
        except Exception as e:
            auth_message = str(e)
            logger.warning(f"Authentication failed (public API still available): {e}")
        
        # Build response message based on auth status
        if auth_status == "authenticated":
            message = "Account connected successfully! Auto-apply transfers available."
        else:
            message = f"Team {request.team_id} connected. Note: Auto-apply may not work (FPL blocks automated logins). You can still optimize and manually apply transfers."
        
        return AccountConfigResponse(
            status="success",
            session_token=session_token,
            team_id=request.team_id,
            message=message,
        )
        
    except Exception as e:
        logger.error(f"Failed to configure account: {e}")
        raise HTTPException(status_code=500, detail=f"Configuration failed: {str(e)}")


@app.get("/api/v1/account/status", response_model=AccountStatusResponse, tags=["Account"])
async def get_account_status(
    session_token: Optional[str] = Query(None, alias="X-Session-Token", description="Session token"),
):
    """Check if an FPL account is configured and authenticated."""
    if not session_token:
        return AccountStatusResponse(
            configured=False,
            authenticated=False,
        )
    
    creds = account_store.get_credentials(session_token)
    if not creds:
        return AccountStatusResponse(
            configured=False,
            authenticated=False,
        )
    
    # Check if we have an active session
    session = account_store.get_session(session_token)
    
    return AccountStatusResponse(
        configured=True,
        team_id=creds.team_id,
        authenticated=session is not None,
        last_sync=session.created_at if session else None,
    )


@app.delete("/api/v1/account/logout", tags=["Account"])
async def logout_account(
    session_token: str = Query(..., alias="X-Session-Token", description="Session token"),
):
    """Remove stored credentials and logout."""
    global session_clients
    
    # Remove credentials
    removed = account_store.remove_credentials(session_token)
    
    # Close and remove client
    if session_token in session_clients:
        await session_clients[session_token].close()
        del session_clients[session_token]
    
    return {"status": "success" if removed else "not_found", "message": "Logged out"}


# ============ Cookie-Based Authentication ============

@app.get("/api/v1/account/cookie-instructions", tags=["Account"])
async def get_cookie_instructions():
    """
    Get instructions for obtaining FPL session cookies from your browser.
    
    Since FPL blocks automated logins, you can manually provide your session
    cookies to enable direct team modifications.
    """
    return {
        "title": "How to Get Your FPL Session Cookies",
        "steps": [
            "1. Open your browser and go to fantasy.premierleague.com",
            "2. Log in to your FPL account normally",
            "3. Once logged in, open Developer Tools (F12 or right-click → Inspect)",
            "4. Go to the 'Application' tab (Chrome/Edge) or 'Storage' tab (Firefox)",
            "5. In the left sidebar, expand 'Cookies' and click on 'https://fantasy.premierleague.com'",
            "6. Find the cookie named 'pl_profile' - this is your main authentication cookie",
            "7. Double-click the 'Value' field and copy the entire value",
            "8. (Optional) Also copy the 'csrftoken' cookie value for better compatibility",
            "9. Paste the cookie value(s) in the form below",
        ],
        "required_cookies": ["pl_profile"],
        "optional_cookies": ["csrftoken"],
        "notes": [
            "⚠️ Your session cookie expires when you log out of FPL or after some time",
            "⚠️ If transfers fail, refresh your cookies by logging into FPL again",
            "⚠️ Never share your cookies with anyone - they give full access to your account",
            "🔒 Cookies are stored locally in your browser and server session only",
        ],
        "video_guide": None,  # Could add a link to a video tutorial
    }


@app.post("/api/v1/account/set-cookies", tags=["Account"])
async def set_session_cookies(
    team_id: int = Query(..., description="Your FPL team ID"),
    access_token: Optional[str] = Query(None, description="JWT access_token (new FPL auth)"),
    refresh_token: Optional[str] = Query(None, description="JWT refresh_token (new FPL auth)"),
    pl_profile: Optional[str] = Query(None, description="Legacy pl_profile cookie (old FPL auth)"),
    csrftoken: Optional[str] = Query(None, description="Optional csrftoken cookie"),
):
    """
    Set FPL session tokens for authenticated operations.
    
    FPL now uses JWT tokens (access_token, refresh_token) instead of the old
    pl_profile cookie. Both are supported for compatibility.
    
    How to get tokens:
    1. Log into FPL in your browser
    2. Open Console (F12)
    3. Run the command shown in Settings to copy your access_token
    """
    global session_clients
    
    # Require at least one auth method
    if not access_token and not pl_profile:
        raise HTTPException(
            status_code=400, 
            detail="Please provide access_token (recommended) or pl_profile cookie"
        )
    
    try:
        # Generate session token
        import secrets
        session_token = secrets.token_urlsafe(32)
        
        # Create additional cookies dict
        additional_cookies = {}
        if csrftoken:
            additional_cookies["csrftoken"] = csrftoken
        
        # Create FPL client with cookie session
        settings = get_settings()
        client = FPLClient(
            base_url=settings.fpl.base_url,
            team_id=team_id,
        )
        
        # Set the cookies/tokens directly
        session = client.set_session_cookies(
            pl_profile=pl_profile,
            additional_cookies=additional_cookies if additional_cookies else None,
            access_token=access_token,
            refresh_token=refresh_token,
        )
        
        # Store the client with our generated session token
        session_clients[session_token] = client
        
        # Also store in account_store for status checks
        from services.account_store import AccountCredentials
        from datetime import datetime
        account_store._credentials[session_token] = AccountCredentials(
            email="token_auth",
            password="",
            team_id=team_id,
            created_at=datetime.now(),
            session_token=session_token,
        )
        
        auth_type = "JWT token" if access_token else "cookie"
        
        # Try to validate the tokens by fetching team data
        validation_msg = f"{auth_type} set successfully"
        try:
            my_team = await client.get_my_team(team_id)
            validation_msg = f"{auth_type} validated! Found team with {len(my_team.get('picks', []))} players."
        except Exception as e:
            logger.warning(f"Token validation warning (may still work): {e}")
            validation_msg = f"{auth_type} set. Note: Validation returned: {str(e)[:100]}"
        
        return {
            "success": True,
            "session_token": session_token,
            "team_id": team_id,
            "user_id": session.user_id,
            "auth_type": session.auth_type,
            "message": validation_msg,
            "authenticated": client.is_authenticated(),
        }
        
    except Exception as e:
        logger.error(f"Failed to set tokens: {e}")
        raise HTTPException(status_code=400, detail=f"Failed to set tokens: {str(e)}")


@app.post("/api/v1/account/validate-cookies", tags=["Account"])
async def validate_cookies(
    session_token: str = Query(..., alias="X-Session-Token", description="Session token"),
):
    """
    Validate that the current session cookies are still working.
    
    Call this before making transfers to ensure your session is still valid.
    """
    if session_token not in session_clients:
        raise HTTPException(status_code=401, detail="Session not found. Please set cookies first.")
    
    client = session_clients[session_token]
    creds = account_store.get_credentials(session_token)
    
    if not client.is_authenticated():
        return {
            "valid": False,
            "message": "No active session. Please set cookies.",
        }
    
    try:
        team_id = creds.team_id if creds else client.team_id
        my_team = await client.get_my_team(team_id)
        
        return {
            "valid": True,
            "message": "Session is valid!",
            "team_id": team_id,
            "players_count": len(my_team.get("picks", [])),
            "bank": my_team.get("transfers", {}).get("bank", 0) / 10,
            "free_transfers": my_team.get("transfers", {}).get("limit", 1),
        }
    except FPLAuthError as e:
        return {
            "valid": False,
            "message": f"Session expired or invalid: {str(e)}. Please refresh your cookies.",
        }
    except Exception as e:
        return {
            "valid": False,
            "message": f"Validation failed: {str(e)}",
        }


@app.post("/api/v1/account/apply-transfers-with-cookies", tags=["Account"])
async def apply_transfers_with_cookies(
    session_token: str = Query(..., alias="X-Session-Token"),
    transfers_in: List[int] = Query(..., description="List of player IDs to transfer in"),
    transfers_out: List[int] = Query(..., description="List of player IDs to transfer out"),
    use_wildcard: bool = Query(False, description="Use wildcard chip"),
    use_freehit: bool = Query(False, description="Use free hit chip"),
):
    """
    Apply transfers using session cookies.
    
    This endpoint uses your browser session cookies to make actual transfers
    on your FPL account.
    """
    if session_token not in session_clients:
        raise HTTPException(status_code=401, detail="Session not found. Please set cookies first.")
    
    if len(transfers_in) != len(transfers_out):
        raise HTTPException(
            status_code=400, 
            detail=f"Mismatched transfers: {len(transfers_in)} in vs {len(transfers_out)} out"
        )
    
    if len(transfers_in) == 0:
        return {
            "success": True,
            "message": "No transfers to make",
            "transfers_made": 0,
        }
    
    client = session_clients[session_token]
    creds = account_store.get_credentials(session_token)
    team_id = creds.team_id if creds else client.team_id
    
    # Build transfer payload
    transfers = [
        {"element_in": pin, "element_out": pout}
        for pin, pout in zip(transfers_in, transfers_out)
    ]
    
    # Determine chip
    chip = None
    if use_wildcard:
        chip = "wildcard"
    elif use_freehit:
        chip = "freehit"
    
    try:
        result = await client.make_transfers(
            transfers=transfers,
            chip=chip,
            team_id=team_id,
        )
        
        return {
            "success": True,
            "message": f"Successfully made {len(transfers)} transfer(s)!",
            "transfers_made": len(transfers),
            "chip_used": chip,
            "response": result,
        }
        
    except FPLAuthError as e:
        logger.error(f"Transfer auth error: {e}")
        raise HTTPException(
            status_code=401,
            detail=f"Authentication failed. Please refresh your cookies. Error: {str(e)}"
        )
    except FPLClientError as e:
        logger.error(f"Transfer failed: {e}")
        raise HTTPException(
            status_code=400,
            detail=f"Transfer failed: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Unexpected error during transfer: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Transfer failed: {str(e)}"
        )


# ============ Chip Strategy ============

@app.get("/api/v1/chips/status", response_model=ChipStatus, tags=["Chips"])
async def get_chip_status(
    session_token: Optional[str] = Query(None, alias="X-Session-Token"),
    client: FPLClient = Depends(get_session_client),
):
    """Get current chip availability status."""
    try:
        # Get chip history from FPL API
        bootstrap = await client.get_bootstrap()
        
        # Default all available
        status = ChipStatus(
            wildcard_available=True,
            freehit_available=True,
            triple_captain_available=True,
            bench_boost_available=True,
        )
        
        # If we have team configured, check actual chip usage
        creds = account_store.get_credentials(session_token) if session_token else None
        if creds or client.team_id:
            team_id = creds.team_id if creds else client.team_id
            try:
                history = await client.get_entry_history(team_id)
                chips_used = history.get("chips", [])
                
                for chip in chips_used:
                    chip_name = chip.get("name", "").lower()
                    gw = chip.get("event")
                    
                    if "wildcard" in chip_name:
                        status.wildcard_available = False
                        status.wildcard_used_gw = gw
                    elif "freehit" in chip_name or "free_hit" in chip_name:
                        status.freehit_available = False
                        status.freehit_used_gw = gw
                    elif "3xc" in chip_name or "triple" in chip_name:
                        status.triple_captain_available = False
                        status.triple_captain_used_gw = gw
                    elif "bboost" in chip_name or "bench" in chip_name:
                        status.bench_boost_available = False
                        status.bench_boost_used_gw = gw
                        
            except Exception as e:
                logger.warning(f"Could not fetch chip history: {e}")
        
        return status
        
    except Exception as e:
        logger.error(f"Failed to get chip status: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/chips/strategy", response_model=ChipStrategyResponse, tags=["Chips"])
async def get_chip_strategy(
    request: ChipStrategyRequest,
    session_token: Optional[str] = Query(None, alias="X-Session-Token"),
    client: FPLClient = Depends(get_session_client),
):
    """Get recommendations for when to use each chip."""
    try:
        # Update fixtures in strategy service
        fixtures = await client.get_fixtures()
        chip_strategy_service.update_fixtures(fixtures)
        
        # Get current squad for analysis
        squad_players = []
        creds = account_store.get_credentials(session_token) if session_token else None
        if creds or client.team_id:
            team_id = creds.team_id if creds else client.team_id
            try:
                picks = await client.get_my_team(team_id)
                bootstrap = await client.get_bootstrap()
                
                # Map player IDs to player data
                players_map = {p["id"]: p for p in bootstrap.get("elements", [])}
                
                for pick in picks.get("picks", []):
                    player_id = pick.get("element")
                    if player_id and player_id in players_map:
                        squad_players.append(players_map[player_id])
                        
            except Exception as e:
                logger.warning(f"Could not fetch squad for chip strategy: {e}")
        
        # Get chip status
        chip_status = request.chip_status
        if not chip_status:
            chip_status = await get_chip_status(session_token, client)
        
        # Convert to domain type
        chip_status_domain = ChipStatusDomain(
            wildcard_available=chip_status.wildcard_available,
            wildcard_used_gw=chip_status.wildcard_used_gw,
            freehit_available=chip_status.freehit_available,
            freehit_used_gw=chip_status.freehit_used_gw,
            triple_captain_available=chip_status.triple_captain_available,
            triple_captain_used_gw=chip_status.triple_captain_used_gw,
            bench_boost_available=chip_status.bench_boost_available,
            bench_boost_used_gw=chip_status.bench_boost_used_gw,
        )
        
        # Get recommendations
        recommendations = chip_strategy_service.get_all_recommendations(
            current_gameweek=request.current_gameweek,
            squad_players=squad_players,
            chip_status=chip_status_domain,
            horizon=request.horizon,
        )
        
        return ChipStrategyResponse(
            current_gameweek=request.current_gameweek,
            recommendations=[
                ChipRecommendation(
                    chip=ChipType(rec.chip.value),
                    recommended_gameweek=rec.recommended_gameweek,
                    confidence=rec.confidence,
                    reason=rec.reason,
                    expected_points_gain=rec.expected_points_gain,
                )
                for rec in recommendations
            ],
            blank_gameweeks=chip_strategy_service.BLANK_GAMEWEEKS,
            double_gameweeks=chip_strategy_service.DOUBLE_GAMEWEEKS,
        )
        
    except Exception as e:
        logger.error(f"Chip strategy failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============ Enhanced Optimization with Team Context ============

@app.post("/api/v1/optimize/smart", response_model=OptimizeWithChipsResponse, tags=["Optimization"])
async def optimize_with_team_context(
    request: OptimizeWithChipsRequest,
    session_token: Optional[str] = Query(None, alias="X-Session-Token"),
    client: FPLClient = Depends(get_session_client),
    xpts: ExpectedPointsService = Depends(get_xpts_service),
):
    """
    Smart optimization that:
    1. Automatically fetches your current team
    2. Considers your available chips
    3. Recommends if you should use a chip this week
    4. Generates optimal transfer plan
    """
    try:
        # Import optimizer modules
        from fpl_opt.config import OptimizerConfig
        from fpl_opt.optimizer import SquadOptimizer
        from fpl_opt.domain import Player
        from fpl_opt.positions import Position
        from fpl_opt.advice import TransferAdvisor
        
        # Get current team if we have credentials
        current_squad_ids = request.current_squad_ids or []
        free_transfers = request.free_transfers
        bank = 0.0
        team_value = request.budget
        
        creds = account_store.get_credentials(session_token) if session_token else None
        if creds or client.team_id:
            team_id = creds.team_id if creds else client.team_id
            try:
                # Try authenticated endpoint first for full data
                picks = await client.get_my_team(team_id)
                current_squad_ids = [p["element"] for p in picks.get("picks", [])]
                
                # Get transfer info
                transfers = picks.get("transfers", {})
                free_transfers = transfers.get("limit", 1) - transfers.get("made", 0)
                if free_transfers < 0:
                    free_transfers = 0
                    
                bank = transfers.get("bank", 0) / 10.0
                team_value = transfers.get("value", 1000) / 10.0
                
                logger.info(f"Loaded team {team_id} (authenticated): {len(current_squad_ids)} players, {free_transfers} FT, {bank}m bank")
                
            except Exception as e:
                logger.warning(f"Authenticated endpoint failed, trying public endpoint: {e}")
                # Fallback to public endpoint
                try:
                    current_gw = await client.get_current_gameweek()
                    picks_data = await client.get_entry_picks(current_gw, team_id)
                    current_squad_ids = [p["element"] for p in picks_data.get("picks", [])]
                    
                    # Get entry info for value
                    entry = await client.get_entry(team_id)
                    team_value = entry.get("last_deadline_value", 1000) / 10.0
                    bank = entry.get("last_deadline_bank", 0) / 10.0
                    
                    # Entry history for transfers
                    entry_history = picks_data.get("entry_history", {})
                    free_transfers = max(1, 2 - entry_history.get("event_transfers", 0))
                    
                    logger.info(f"Loaded team {team_id} (public): {len(current_squad_ids)} players, {free_transfers} FT, {bank}m bank")
                except Exception as e2:
                    logger.error(f"Could not fetch current team from any endpoint: {e2}")
        
        # Get chip status and recommendations
        chip_recommendation = None
        all_chip_recommendations = []
        
        if request.consider_chips:
            try:
                chip_status = request.chip_status
                if not chip_status:
                    chip_status = await get_chip_status(session_token, client)
                
                # Get squad details for chip analysis
                bootstrap = await client.get_bootstrap()
                players_map = {p["id"]: p for p in bootstrap.get("elements", [])}
                squad_players = [players_map.get(pid, {}) for pid in current_squad_ids if pid in players_map]
                
                chip_status_domain = ChipStatusDomain(
                    wildcard_available=chip_status.wildcard_available,
                    freehit_available=chip_status.freehit_available,
                    triple_captain_available=chip_status.triple_captain_available,
                    bench_boost_available=chip_status.bench_boost_available,
                )
                
                fixtures = await client.get_fixtures()
                chip_strategy_service.update_fixtures(fixtures)
                
                all_recommendations = chip_strategy_service.get_all_recommendations(
                    current_gameweek=request.gameweek,
                    squad_players=squad_players,
                    chip_status=chip_status_domain,
                )
                
                all_chip_recommendations = [
                    ChipRecommendation(
                        chip=ChipType(rec.chip.value),
                        recommended_gameweek=rec.recommended_gameweek,
                        confidence=rec.confidence,
                        reason=rec.reason,
                        expected_points_gain=rec.expected_points_gain,
                    )
                    for rec in all_recommendations
                ]
                
                # Find recommendation for this gameweek
                for rec in all_recommendations:
                    if rec.recommended_gameweek == request.gameweek and rec.confidence >= 0.7:
                        chip_recommendation = ChipRecommendation(
                            chip=ChipType(rec.chip.value),
                            recommended_gameweek=rec.recommended_gameweek,
                            confidence=rec.confidence,
                            reason=rec.reason,
                            expected_points_gain=rec.expected_points_gain,
                        )
                        break
                        
            except Exception as e:
                logger.warning(f"Chip strategy failed: {e}")
        
        # Adjust budget for bank
        effective_budget = team_value + bank
        
        # Get predictions
        players = await client.get_all_players()
        fixtures = await client.get_fixtures(gameweek=request.gameweek)
        predictions = xpts.predict(players, request.gameweek, horizon=request.horizon, fixtures=fixtures)
        
        # Convert to domain objects
        domain_players = []
        for pred in predictions:
            ep_by_week = pred.ep_by_week or {1: pred.expected_points}
            domain_players.append(Player(
                player_id=pred.player_id,
                name=pred.name,
                club_id=pred.club_id,
                position=Position.from_any(pred.position),
                price=pred.price,
                ep_by_week=ep_by_week,
            ))
        
        # Build config
        positions_quota = request.positions_quota or {"GK": 2, "DEF": 5, "MID": 5, "FWD": 3}
        captain_positions = None
        if request.captain_allowed_positions:
            captain_positions = [p.value for p in request.captain_allowed_positions]
        
        config = OptimizerConfig(
            budget=effective_budget,
            max_per_club=request.max_per_club,
            horizon=request.horizon,
            discount=request.discount,
            positions_quota=positions_quota,
            captain_allowed_positions=captain_positions,
            must_include_ids=request.must_include_ids,
            must_exclude_ids=request.must_exclude_ids,
            force_names=request.force_names,
        )
        
        # Run optimization
        optimizer = SquadOptimizer(domain_players, config)
        result = optimizer.optimize()
        
        # Build response with proper starting XI sorting
        pred_map = {p.player_id: p for p in predictions}
        
        # Sort squad into valid starting XI (1 GK, valid formation) and bench
        starters, bench = sort_squad_for_starting_xi(
            players=result.squad.players,
            get_position=lambda p: p.position.value,
            get_xpts=lambda p: pred_map.get(p.player_id).expected_points if pred_map.get(p.player_id) else 0,
        )
        
        squad_players = []
        
        # Add starters
        for player in starters:
            pred = pred_map.get(player.player_id)
            is_captain = player.player_id in result.squad.captain_by_week.values()
            
            squad_players.append(SquadPlayer(
                player_id=player.player_id,
                name=player.name,
                web_name=player.name,
                club_id=player.club_id,
                position=PositionEnum(player.position.value),
                price=player.price,
                is_captain=is_captain,
                is_vice_captain=False,
                is_starter=True,
                bench_order=None,
                expected_points=pred.expected_points if pred else None,
            ))
        
        # Add bench players
        for i, player in enumerate(bench):
            pred = pred_map.get(player.player_id)
            is_captain = player.player_id in result.squad.captain_by_week.values()
            
            squad_players.append(SquadPlayer(
                player_id=player.player_id,
                name=player.name,
                web_name=player.name,
                club_id=player.club_id,
                position=PositionEnum(player.position.value),
                price=player.price,
                is_captain=is_captain,
                is_vice_captain=False,
                is_starter=False,
                bench_order=i + 1,
                expected_points=pred.expected_points if pred else None,
            ))
        
        # Build captaincy list
        captaincy = []
        for week, cap_id in result.squad.captain_by_week.items():
            cap_player = next((p for p in result.squad.players if p.player_id == cap_id), None)
            captaincy.append(CaptaincyByWeek(
                week=week,
                captain_id=cap_id,
                captain_name=cap_player.name if cap_player else None,
            ))
        
        # Calculate transfer advice
        transfer_plan = None
        if current_squad_ids:
            advice = TransferAdvisor.suggest(
                current_ids=current_squad_ids,
                optimal_ids=result.squad.get_ids(),
                free_transfers=free_transfers,
                hit_cost=request.transfer_cost,
            )
            
            out_ids = set(current_squad_ids) - set(result.squad.get_ids())
            in_ids = set(result.squad.get_ids()) - set(current_squad_ids)
            
            players_out = []
            players_in = []
            
            for pid in out_ids:
                player = next((p for p in domain_players if p.player_id == pid), None)
                if player:
                    players_out.append(SquadPlayer(
                        player_id=pid,
                        name=player.name,
                        club_id=player.club_id,
                        position=PositionEnum(player.position.value),
                        price=player.price,
                    ))
            
            for pid in in_ids:
                player = next((p for p in domain_players if p.player_id == pid), None)
                if player:
                    players_in.append(SquadPlayer(
                        player_id=pid,
                        name=player.name,
                        club_id=player.club_id,
                        position=PositionEnum(player.position.value),
                        price=player.price,
                    ))
            
            transfer_plan = TransferPlan(
                players_out=players_out,
                players_in=players_in,
                transfer_count=len(advice["in"]),
                free_transfers_used=min(len(advice["in"]), free_transfers),
                hits_taken=advice["hits"],
                points_cost=advice["points_penalty"],
            )
        
        return OptimizeWithChipsResponse(
            status="ok",
            stored=None,
            result=Squad(
                players=squad_players,
                total_value=sum(p.price for p in squad_players),
                bank=bank,
                expected_points=result.objective_value,
            ),
            captaincy=captaincy,
            meta=OptimizeMeta(
                objective_value=result.objective_value,
                weeks=result.meta.get("weeks", [request.gameweek]),
                discount=result.meta.get("discount", request.discount),
                budget=effective_budget,
                max_per_club=result.meta.get("max_per_club", request.max_per_club),
                variant=request.variant,
            ),
            transfer_plan=transfer_plan,
            chip_recommendation=chip_recommendation,
            all_chip_recommendations=all_chip_recommendations,
        )
        
    except Exception as e:
        logger.error(f"Smart optimization failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Optimization failed: {str(e)}")


# ============ Scheduler Configuration ============

# In-memory scheduler config (would be persisted in production)
scheduler_configs: Dict[str, ScheduleConfig] = {}

@app.get("/api/v1/scheduler/status", response_model=ScheduleStatus, tags=["Scheduler"])
async def get_scheduler_status(
    session_token: Optional[str] = Query(None, alias="X-Session-Token"),
    client: FPLClient = Depends(get_session_client),
):
    """Get current scheduler status."""
    config = scheduler_configs.get(session_token or "default")
    
    # Get next deadline
    next_deadline = None
    try:
        bootstrap = await client.get_bootstrap()
        for event in bootstrap.get("events", []):
            if event.get("is_next"):
                next_deadline = datetime.fromisoformat(
                    event["deadline_time"].replace("Z", "+00:00")
                )
                break
    except Exception:
        pass
    
    if not config:
        return ScheduleStatus(
            enabled=False,
            next_deadline=next_deadline,
        )
    
    # Calculate next run time
    next_run = None
    if config.enabled and next_deadline:
        from datetime import timedelta
        next_run = next_deadline - timedelta(hours=config.hours_before_deadline)
    
    return ScheduleStatus(
        enabled=config.enabled,
        next_run=next_run,
        next_deadline=next_deadline,
    )


@app.post("/api/v1/scheduler/configure", tags=["Scheduler"])
async def configure_scheduler(
    config: ScheduleConfig,
    session_token: Optional[str] = Query(None, alias="X-Session-Token"),
):
    """Configure automatic optimization before gameweek deadlines."""
    key = session_token or "default"
    scheduler_configs[key] = config
    
    logger.info(f"Scheduler configured: enabled={config.enabled}, hours_before={config.hours_before_deadline}")
    
    return {
        "status": "success",
        "message": f"Scheduler {'enabled' if config.enabled else 'disabled'}",
        "config": config.model_dump(),
    }


# ============ Lambda Handler ============

# Mangum adapter for AWS Lambda
handler = Mangum(app, lifespan="on")

