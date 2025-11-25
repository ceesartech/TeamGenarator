"""
FPL API Client - Handles all communication with the Fantasy Premier League API.

This client provides both public (unauthenticated) and private (authenticated)
endpoints for accessing FPL data and managing user teams.
"""

import asyncio
import logging
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone
import aiohttp
from dataclasses import dataclass

logger = logging.getLogger(__name__)


class FPLClientError(Exception):
    """Base exception for FPL client errors."""
    pass


class FPLAuthError(FPLClientError):
    """Authentication error with FPL API."""
    pass


class FPLRateLimitError(FPLClientError):
    """Rate limit exceeded on FPL API."""
    pass


class FPLNotFoundError(FPLClientError):
    """Requested resource not found."""
    pass


@dataclass
class FPLSession:
    """Stores FPL session data after authentication."""
    session_cookie: str
    csrf_token: str
    user_id: int
    expires_at: Optional[datetime] = None
    
    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return datetime.now(timezone.utc) > self.expires_at


class FPLClient:
    """
    Client for the Fantasy Premier League API.
    
    Supports both unauthenticated endpoints (bootstrap, fixtures, live data)
    and authenticated endpoints (team management, transfers).
    """
    
    BASE_URL = "https://fantasy.premierleague.com/api"
    LOGIN_URL = "https://users.premierleague.com/accounts/login/"
    
    # Unauthenticated endpoints
    ENDPOINTS = {
        "bootstrap": "/bootstrap-static/",
        "fixtures": "/fixtures/",
        "fixture_gw": "/fixtures/?event={gw}",
        "element_summary": "/element-summary/{player_id}/",
        "event_live": "/event/{gw}/live/",
        "leagues_classic": "/leagues-classic/{league_id}/standings/",
        "leagues_h2h": "/leagues-h2h/{league_id}/standings/",
    }
    
    # Authenticated endpoints
    AUTH_ENDPOINTS = {
        "entry": "/entry/{team_id}/",
        "entry_history": "/entry/{team_id}/history/",
        "entry_event": "/entry/{team_id}/event/{gw}/picks/",
        "my_team": "/my-team/{team_id}/",
        "transfers": "/transfers/",
        "entry_transfers": "/entry/{team_id}/transfers/",
    }
    
    def __init__(
        self,
        base_url: Optional[str] = None,
        email: Optional[str] = None,
        password: Optional[str] = None,
        team_id: Optional[int] = None,
        timeout: int = 30,
    ):
        self.base_url = (base_url or self.BASE_URL).rstrip("/")
        self.email = email
        self.password = password
        self.team_id = team_id
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self._session: Optional[FPLSession] = None
        self._http_session: Optional[aiohttp.ClientSession] = None
        
        # Cache for bootstrap data
        self._bootstrap_cache: Optional[Dict[str, Any]] = None
        self._bootstrap_cached_at: Optional[datetime] = None
        self._cache_ttl_seconds = 300  # 5 minutes
    
    async def __aenter__(self):
        self._http_session = aiohttp.ClientSession(timeout=self.timeout)
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._http_session:
            await self._http_session.close()
            self._http_session = None
    
    def _get_session(self) -> aiohttp.ClientSession:
        if self._http_session is None:
            self._http_session = aiohttp.ClientSession(timeout=self.timeout)
        return self._http_session
    
    async def close(self):
        """Close the HTTP session."""
        if self._http_session:
            await self._http_session.close()
            self._http_session = None
    
    # ============ Authentication ============
    
    async def authenticate(self, email: Optional[str] = None, password: Optional[str] = None) -> FPLSession:
        """
        Authenticate with FPL using email and password.
        Returns a session object that can be used for authenticated requests.
        """
        email = email or self.email
        password = password or self.password
        
        if not email or not password:
            raise FPLAuthError("Email and password are required for authentication")
        
        session = self._get_session()
        
        # FPL uses a standard login flow with CSRF token
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; FPLOptimizer/1.0)",
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/x-www-form-urlencoded",
            "Origin": "https://fantasy.premierleague.com",
            "Referer": "https://fantasy.premierleague.com/",
        }
        
        payload = {
            "login": email,
            "password": password,
            "app": "plfpl-web",
            "redirect_uri": "https://fantasy.premierleague.com/",
        }
        
        try:
            async with session.post(
                self.LOGIN_URL,
                data=payload,
                headers=headers,
                allow_redirects=False
            ) as response:
                if response.status not in (200, 302):
                    logger.warning(f"FPL login failed with status {response.status}")
                    raise FPLAuthError(f"Login failed with status {response.status}")
                
                # Extract cookies
                cookies = response.cookies
                pl_profile = cookies.get("pl_profile")
                
                if not pl_profile:
                    raise FPLAuthError("Failed to obtain session cookie")
                
                # Try to extract user ID from cookie or subsequent call
                user_id = 0
                csrf_token = ""
                
                self._session = FPLSession(
                    session_cookie=pl_profile.value,
                    csrf_token=csrf_token,
                    user_id=user_id,
                )
                
                logger.info("Successfully authenticated with FPL")
                return self._session
                
        except aiohttp.ClientError as e:
            logger.error(f"Network error during FPL authentication: {e}")
            raise FPLClientError(f"Network error: {e}") from e
    
    def is_authenticated(self) -> bool:
        """Check if we have a valid session."""
        return self._session is not None and not self._session.is_expired()
    
    # ============ Public Endpoints ============
    
    async def _request(
        self,
        endpoint: str,
        method: str = "GET",
        authenticated: bool = False,
        data: Optional[Dict] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Make a request to the FPL API."""
        url = f"{self.base_url}{endpoint}"
        session = self._get_session()
        
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; FPLOptimizer/1.0)",
            "Accept": "application/json",
        }
        
        if authenticated:
            if not self.is_authenticated():
                await self.authenticate()
            if self._session:
                headers["Cookie"] = f"pl_profile={self._session.session_cookie}"
                if self._session.csrf_token:
                    headers["X-CSRFToken"] = self._session.csrf_token
        
        try:
            async with session.request(
                method,
                url,
                headers=headers,
                json=data if method in ("POST", "PUT", "PATCH") else None,
                **kwargs
            ) as response:
                if response.status == 404:
                    raise FPLNotFoundError(f"Resource not found: {endpoint}")
                if response.status == 429:
                    raise FPLRateLimitError("Rate limit exceeded. Please wait before retrying.")
                if response.status == 401:
                    self._session = None  # Clear invalid session
                    raise FPLAuthError("Authentication required or session expired")
                
                response.raise_for_status()
                return await response.json()
                
        except aiohttp.ClientError as e:
            logger.error(f"FPL API request failed: {e}")
            raise FPLClientError(f"Request failed: {e}") from e
    
    async def get_bootstrap(self, force_refresh: bool = False) -> Dict[str, Any]:
        """
        Get bootstrap-static data (players, teams, gameweeks, etc.)
        This is cached for performance.
        """
        now = datetime.now(timezone.utc)
        
        if not force_refresh and self._bootstrap_cache and self._bootstrap_cached_at:
            age = (now - self._bootstrap_cached_at).total_seconds()
            if age < self._cache_ttl_seconds:
                return self._bootstrap_cache
        
        data = await self._request("/bootstrap-static/")
        self._bootstrap_cache = data
        self._bootstrap_cached_at = now
        return data
    
    async def get_fixtures(self, gameweek: Optional[int] = None) -> List[Dict[str, Any]]:
        """Get fixtures, optionally filtered by gameweek."""
        if gameweek:
            return await self._request(f"/fixtures/?event={gameweek}")
        return await self._request("/fixtures/")
    
    async def get_player_summary(self, player_id: int) -> Dict[str, Any]:
        """Get detailed summary for a specific player."""
        return await self._request(f"/element-summary/{player_id}/")
    
    async def get_event_live(self, gameweek: int) -> Dict[str, Any]:
        """Get live data for a gameweek (points, bonus, etc.)"""
        return await self._request(f"/event/{gameweek}/live/")
    
    async def get_current_gameweek(self) -> int:
        """Get the current gameweek number."""
        bootstrap = await self.get_bootstrap()
        for event in bootstrap.get("events", []):
            if event.get("is_current"):
                return event["id"]
        # If no current, find the next one
        for event in bootstrap.get("events", []):
            if event.get("is_next"):
                return event["id"]
        return 1
    
    async def get_all_players(self) -> List[Dict[str, Any]]:
        """Get all players with their basic info."""
        bootstrap = await self.get_bootstrap()
        return bootstrap.get("elements", [])
    
    async def get_all_teams(self) -> List[Dict[str, Any]]:
        """Get all Premier League teams."""
        bootstrap = await self.get_bootstrap()
        return bootstrap.get("teams", [])
    
    async def get_all_gameweeks(self) -> List[Dict[str, Any]]:
        """Get all gameweek information."""
        bootstrap = await self.get_bootstrap()
        return bootstrap.get("events", [])
    
    # ============ Authenticated Endpoints ============
    
    async def get_entry(self, team_id: Optional[int] = None) -> Dict[str, Any]:
        """Get entry (team) summary for a manager."""
        team_id = team_id or self.team_id
        if not team_id:
            raise FPLClientError("Team ID is required")
        return await self._request(f"/entry/{team_id}/", authenticated=False)
    
    async def get_entry_history(self, team_id: Optional[int] = None) -> Dict[str, Any]:
        """Get historical performance for a team."""
        team_id = team_id or self.team_id
        if not team_id:
            raise FPLClientError("Team ID is required")
        return await self._request(f"/entry/{team_id}/history/", authenticated=False)
    
    async def get_entry_picks(self, gameweek: int, team_id: Optional[int] = None) -> Dict[str, Any]:
        """Get picks for a specific gameweek."""
        team_id = team_id or self.team_id
        if not team_id:
            raise FPLClientError("Team ID is required")
        return await self._request(f"/entry/{team_id}/event/{gameweek}/picks/", authenticated=False)
    
    async def get_my_team(self, team_id: Optional[int] = None) -> Dict[str, Any]:
        """Get current team state (requires authentication)."""
        team_id = team_id or self.team_id
        if not team_id:
            raise FPLClientError("Team ID is required")
        return await self._request(f"/my-team/{team_id}/", authenticated=True)
    
    async def get_transfers_history(self, team_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """Get transfer history for a team."""
        team_id = team_id or self.team_id
        if not team_id:
            raise FPLClientError("Team ID is required")
        return await self._request(f"/entry/{team_id}/transfers/", authenticated=False)
    
    async def make_transfers(
        self,
        transfers: List[Dict[str, int]],
        chip: Optional[str] = None,
        team_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Make transfers on the authenticated account.
        
        Args:
            transfers: List of {"element_in": id, "element_out": id}
            chip: Optional chip to play ("wildcard", "freehit", "bboost", "3xc")
            team_id: Team ID (uses default if not provided)
        
        Returns:
            Response from FPL API
        """
        team_id = team_id or self.team_id
        if not team_id:
            raise FPLClientError("Team ID is required")
        
        if not self.is_authenticated():
            await self.authenticate()
        
        payload = {
            "confirmed": True,
            "entry": team_id,
            "event": await self.get_current_gameweek(),
            "transfers": transfers,
        }
        
        if chip:
            payload["chip"] = chip
        
        return await self._request(
            "/transfers/",
            method="POST",
            authenticated=True,
            data=payload,
        )
    
    async def set_lineup(
        self,
        picks: List[Dict[str, Any]],
        chip: Optional[str] = None,
        team_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Set the lineup (captain, bench order, etc.)
        
        Args:
            picks: List of player picks with position, is_captain, is_vice_captain
            chip: Optional chip to play
            team_id: Team ID
        """
        team_id = team_id or self.team_id
        if not team_id:
            raise FPLClientError("Team ID is required")
        
        if not self.is_authenticated():
            await self.authenticate()
        
        payload = {
            "picks": picks,
        }
        
        if chip:
            payload["chip"] = chip
        
        return await self._request(
            f"/my-team/{team_id}/",
            method="POST",
            authenticated=True,
            data=payload,
        )


# Synchronous wrapper for non-async contexts
class FPLClientSync:
    """Synchronous wrapper for FPLClient."""
    
    def __init__(self, **kwargs):
        self._async_client = FPLClient(**kwargs)
    
    def _run(self, coro):
        """Run a coroutine synchronously."""
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        return loop.run_until_complete(coro)
    
    def get_bootstrap(self, **kwargs) -> Dict[str, Any]:
        return self._run(self._async_client.get_bootstrap(**kwargs))
    
    def get_fixtures(self, **kwargs) -> List[Dict[str, Any]]:
        return self._run(self._async_client.get_fixtures(**kwargs))
    
    def get_all_players(self) -> List[Dict[str, Any]]:
        return self._run(self._async_client.get_all_players())
    
    def get_current_gameweek(self) -> int:
        return self._run(self._async_client.get_current_gameweek())
    
    def close(self):
        self._run(self._async_client.close())

