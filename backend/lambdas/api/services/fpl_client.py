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
    session_cookie: str  # Can be pl_profile (old) or access_token (new)
    csrf_token: str
    user_id: int
    expires_at: Optional[datetime] = None
    # Additional cookies that may be needed
    cookies: Optional[Dict[str, str]] = None
    # New JWT-based auth
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    auth_type: str = "cookie"  # "cookie" (old) or "jwt" (new)
    
    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return datetime.now(timezone.utc) > self.expires_at
    
    def get_cookie_header(self) -> str:
        """Build the cookie header string for requests."""
        parts = []
        
        # New JWT-based auth - include access_token in cookies
        if self.access_token:
            parts.append(f"access_token={self.access_token}")
        if self.refresh_token:
            parts.append(f"refresh_token={self.refresh_token}")
            
        # Old-style pl_profile cookie
        if self.session_cookie and not self.access_token:
            parts.append(f"pl_profile={self.session_cookie}")
            
        # Any additional cookies
        if self.cookies:
            for key, value in self.cookies.items():
                if key not in ["pl_profile", "access_token", "refresh_token"]:
                    parts.append(f"{key}={value}")
        return "; ".join(parts)
    
    def get_auth_header(self) -> Optional[str]:
        """Get Authorization header for JWT auth."""
        if self.access_token:
            return f"Bearer {self.access_token}"
        return None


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
        self._cookie_jar: Optional[aiohttp.CookieJar] = None
        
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
        
        Note: FPL authentication is complex and may require additional steps.
        This implementation follows the standard flow but may need updates
        if FPL changes their login process.
        """
        email = email or self.email
        password = password or self.password
        
        if not email or not password:
            raise FPLAuthError("Email and password are required for authentication")
        
        # Create a new session with cookie jar to properly track cookies
        jar = aiohttp.CookieJar()
        async with aiohttp.ClientSession(cookie_jar=jar, timeout=self.timeout) as session:
            
            # Step 1: Get the login page first to get any required cookies/tokens
            login_page_headers = {
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            }
            
            try:
                async with session.get(
                    "https://users.premierleague.com/accounts/login/",
                    headers=login_page_headers,
                ) as login_page:
                    logger.info(f"Login page status: {login_page.status}")
            except Exception as e:
                logger.warning(f"Could not fetch login page: {e}")
            
            # Step 2: Submit login form
            login_headers = {
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
                "Content-Type": "application/x-www-form-urlencoded",
                "Origin": "https://users.premierleague.com",
                "Referer": "https://users.premierleague.com/accounts/login/",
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
                    headers=login_headers,
                    allow_redirects=True
                ) as response:
                    logger.info(f"FPL login response status: {response.status}")
                    logger.info(f"FPL login final URL: {response.url}")
                    
                    # Check cookies from the cookie jar
                    fpl_url = "https://fantasy.premierleague.com"
                    from yarl import URL
                    cookies_for_fpl = jar.filter_cookies(URL(fpl_url))
                    logger.info(f"Cookies for FPL domain: {list(cookies_for_fpl.keys())}")
                    
                    # Also check users.premierleague.com cookies
                    users_url = "https://users.premierleague.com"
                    cookies_for_users = jar.filter_cookies(URL(users_url))
                    logger.info(f"Cookies for users domain: {list(cookies_for_users.keys())}")
                    
                    # Look for pl_profile in any domain
                    pl_profile = None
                    for cookie in jar:
                        logger.info(f"Cookie: {cookie.key} = {cookie.value[:20]}... (domain: {cookie.get('domain', 'unknown')})")
                        if cookie.key == "pl_profile":
                            pl_profile = cookie.value
                            break
                    
                    if not pl_profile:
                        # Check response text for error messages
                        response_text = await response.text()
                        
                        if "incorrect" in response_text.lower() or "invalid" in response_text.lower():
                            raise FPLAuthError("Invalid email or password. Please check your FPL credentials.")
                        
                        if "too many" in response_text.lower() or "rate" in response_text.lower():
                            raise FPLAuthError("Too many login attempts. Please wait a few minutes and try again.")
                        
                        # Log part of response for debugging
                        logger.warning(f"Login response (first 500 chars): {response_text[:500]}")
                        
                        raise FPLAuthError(
                            "FPL login failed. Please verify: "
                            "1) You're using your EMAIL (not username) for login, "
                            "2) Your password is correct, "
                            "3) You don't have 2FA enabled on your FPL account."
                        )
                    
                    self._session = FPLSession(
                        session_cookie=pl_profile,
                        csrf_token="",
                        user_id=0,
                    )
                    
                    # Store the cookie jar for future requests
                    self._cookie_jar = jar
                    
                    logger.info("Successfully authenticated with FPL")
                    return self._session
                    
            except FPLAuthError:
                raise
            except aiohttp.ClientError as e:
                logger.error(f"Network error during FPL authentication: {e}")
                raise FPLClientError(f"Network error: {e}") from e
            except Exception as e:
                logger.error(f"Unexpected error during FPL authentication: {e}")
                raise FPLAuthError(f"Authentication failed: {e}") from e
    
    def is_authenticated(self) -> bool:
        """Check if we have a valid session."""
        return self._session is not None and not self._session.is_expired()
    
    def set_session_cookies(
        self,
        pl_profile: Optional[str] = None,
        additional_cookies: Optional[Dict[str, str]] = None,
        user_id: Optional[int] = None,
        access_token: Optional[str] = None,
        refresh_token: Optional[str] = None,
    ) -> FPLSession:
        """
        Set session cookies/tokens directly, bypassing the login process.
        
        This allows users to provide their session data extracted from
        their browser after manually logging in to FPL.
        
        FPL now uses JWT tokens (access_token, refresh_token) instead of
        the old pl_profile cookie. Both are supported for compatibility.
        
        How to get tokens from browser:
        1. Log in to fantasy.premierleague.com in your browser
        2. Open Developer Tools (F12)
        3. Go to Console tab
        4. Run: document.cookie (and find access_token)
        
        Args:
            pl_profile: The old pl_profile cookie value (deprecated)
            additional_cookies: Optional dict of other cookies
            user_id: Optional user ID (can be extracted from token)
            access_token: JWT access token (new FPL auth method)
            refresh_token: JWT refresh token (new FPL auth method)
        
        Returns:
            The created FPLSession
        """
        auth_type = "jwt" if access_token else "cookie"
        
        # Try to extract user_id from access_token JWT
        if user_id is None and access_token:
            try:
                import json
                import base64
                # JWT is base64 encoded, split by dots
                parts = access_token.split('.')
                if len(parts) >= 2:
                    # Decode the payload (second part)
                    payload = parts[1]
                    # Add padding if needed
                    padding = 4 - len(payload) % 4
                    if padding != 4:
                        payload += '=' * padding
                    decoded = base64.urlsafe_b64decode(payload)
                    token_data = json.loads(decoded)
                    # The sub field contains the user ID
                    user_id_str = token_data.get("sub", "")
                    logger.info(f"JWT sub (user identifier): {user_id_str}")
                    # Also extract p1.rid which might be the FPL user ID
                    rid = token_data.get("p1.rid", "")
                    logger.info(f"JWT p1.rid: {rid}")
            except Exception as e:
                logger.warning(f"Could not extract user_id from access_token: {e}")
        
        # Try to extract user_id from pl_profile if not provided and no JWT
        if user_id is None and pl_profile and not access_token:
            try:
                import json
                import urllib.parse
                decoded = urllib.parse.unquote(pl_profile)
                profile_data = json.loads(decoded)
                user_id = profile_data.get("pl", {}).get("id", 0)
                logger.info(f"Extracted user_id from pl_profile: {user_id}")
            except Exception as e:
                logger.warning(f"Could not extract user_id from pl_profile: {e}")
        
        if user_id is None:
            user_id = 0
        
        self._session = FPLSession(
            session_cookie=pl_profile or "",
            csrf_token=additional_cookies.get("csrftoken", "") if additional_cookies else "",
            user_id=user_id,
            cookies=additional_cookies,
            access_token=access_token,
            refresh_token=refresh_token,
            auth_type=auth_type,
        )
        
        logger.info(f"Session set (auth_type: {auth_type}, user_id: {user_id})")
        return self._session
    
    def get_session_info(self) -> Optional[Dict[str, Any]]:
        """
        Get information about the current session.
        Useful for debugging and displaying session status in UI.
        """
        if not self._session:
            return None
        
        return {
            "authenticated": self.is_authenticated(),
            "user_id": self._session.user_id,
            "has_csrf_token": bool(self._session.csrf_token),
            "has_cookies": bool(self._session.cookies),
            "is_expired": self._session.is_expired(),
        }
    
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
        
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json",
            "Accept-Language": "en-US,en;q=0.9",
            "Origin": "https://fantasy.premierleague.com",
            "Referer": "https://fantasy.premierleague.com/",
        }
        
        # For authenticated requests, add cookies/tokens
        if authenticated:
            if not self.is_authenticated():
                # Try to authenticate, but this may fail due to anti-bot
                # If we have manual cookies set, this will use them
                if not self._session:
                    raise FPLAuthError(
                        "Not authenticated. Please provide your access_token via 'Set Cookies' in Settings."
                    )
            
            # Use the cookie jar if available (from automated login)
            if self._cookie_jar:
                async with aiohttp.ClientSession(cookie_jar=self._cookie_jar, timeout=self.timeout) as auth_session:
                    try:
                        # Add CSRF header if we have it
                        if self._session and self._session.csrf_token:
                            headers["X-CSRFToken"] = self._session.csrf_token
                        
                        async with auth_session.request(
                            method,
                            url,
                            headers=headers,
                            json=data if method in ("POST", "PUT", "PATCH") else None,
                            **kwargs
                        ) as response:
                            return await self._handle_response(response, endpoint)
                    except aiohttp.ClientError as e:
                        logger.error(f"FPL API request failed: {e}")
                        raise FPLClientError(f"Request failed: {e}") from e
            
            # Use manual cookies/tokens from session
            elif self._session:
                # Add cookies
                headers["Cookie"] = self._session.get_cookie_header()
                
                # Add Authorization header for JWT auth
                auth_header = self._session.get_auth_header()
                if auth_header:
                    headers["Authorization"] = auth_header
                    
                if self._session.csrf_token:
                    headers["X-CSRFToken"] = self._session.csrf_token
        
        # Make the request
        session = self._get_session()
        try:
            async with session.request(
                method,
                url,
                headers=headers,
                json=data if method in ("POST", "PUT", "PATCH") else None,
                **kwargs
            ) as response:
                return await self._handle_response(response, endpoint)
                
        except aiohttp.ClientError as e:
            logger.error(f"FPL API request failed: {e}")
            raise FPLClientError(f"Request failed: {e}") from e
    
    async def _handle_response(self, response: aiohttp.ClientResponse, endpoint: str) -> Dict[str, Any]:
        """Handle API response, checking for errors."""
        if response.status == 404:
            raise FPLNotFoundError(f"Resource not found: {endpoint}")
        if response.status == 429:
            raise FPLRateLimitError("Rate limit exceeded. Please wait before retrying.")
        if response.status == 401:
            self._session = None
            self._cookie_jar = None
            raise FPLAuthError("Authentication required or session expired. Please refresh your cookies.")
        if response.status == 403:
            raise FPLAuthError("Access forbidden. Your session may have expired. Please refresh your cookies.")
        
        # For non-JSON responses (like some error pages)
        content_type = response.headers.get("Content-Type", "")
        if response.status >= 400:
            text = await response.text()
            logger.error(f"API error {response.status}: {text[:500]}")
            raise FPLClientError(f"API error {response.status}: {text[:200]}")
        
        if "application/json" not in content_type:
            text = await response.text()
            logger.warning(f"Non-JSON response: {text[:200]}")
            # Try to parse anyway
            try:
                import json
                return json.loads(text)
            except:
                raise FPLClientError(f"Unexpected response format: {text[:200]}")
        
        response.raise_for_status()
        return await response.json()
    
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
            raise FPLAuthError(
                "Not authenticated. Please set your session cookies first. "
                "Go to Settings → Set Cookies and paste your pl_profile cookie."
            )
        
        current_gw = await self.get_current_gameweek()
        
        payload = {
            "confirmed": True,
            "entry": team_id,
            "event": current_gw,
            "transfers": transfers,
        }
        
        if chip:
            payload["chip"] = chip
        
        logger.info(f"Making transfers: {len(transfers)} transfer(s) for team {team_id}, GW {current_gw}")
        logger.debug(f"Transfer payload: {payload}")
        
        try:
            result = await self._request(
                "/transfers/",
                method="POST",
                authenticated=True,
                data=payload,
            )
            logger.info(f"Transfer successful: {result}")
            return result
        except FPLAuthError as e:
            logger.error(f"Transfer auth error: {e}")
            raise FPLAuthError(
                "Transfer failed due to authentication. Your session may have expired. "
                "Please refresh your cookies from your browser and try again."
            )
        except FPLClientError as e:
            logger.error(f"Transfer failed: {e}")
            raise
    
    async def make_transfers_with_cookies(
        self,
        transfers: List[Dict[str, int]],
        pl_profile_cookie: str,
        additional_cookies: Optional[Dict[str, str]] = None,
        chip: Optional[str] = None,
        team_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Make transfers using directly provided cookies.
        
        This is a convenience method that sets cookies and makes transfers
        in one call, useful for one-off transfer operations.
        
        Args:
            transfers: List of {"element_in": id, "element_out": id}
            pl_profile_cookie: The pl_profile cookie from browser
            additional_cookies: Optional dict of other cookies (csrftoken, etc.)
            chip: Optional chip to play
            team_id: Team ID (uses default if not provided)
        
        Returns:
            Response from FPL API
        """
        # Set the cookies
        self.set_session_cookies(
            pl_profile=pl_profile_cookie,
            additional_cookies=additional_cookies,
        )
        
        # Make the transfers
        return await self.make_transfers(
            transfers=transfers,
            chip=chip,
            team_id=team_id,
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

