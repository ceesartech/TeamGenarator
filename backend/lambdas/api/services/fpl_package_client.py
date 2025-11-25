"""
FPL Package Client - Uses the 'fpl' Python package for FPL API interactions.

This provides an alternative to our custom FPL client that leverages
the community-maintained 'fpl' package which may have better
authentication handling.
"""

import asyncio
import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass
import aiohttp

logger = logging.getLogger(__name__)


@dataclass
class FPLTransferResult:
    """Result of a transfer operation."""
    success: bool
    message: str
    response: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class FPLPackageClient:
    """
    Client that uses the 'fpl' package for FPL API interactions.
    
    This may have better authentication handling than our custom client.
    """
    
    def __init__(
        self,
        email: Optional[str] = None,
        password: Optional[str] = None,
        team_id: Optional[int] = None,
    ):
        self.email = email
        self.password = password
        self.team_id = team_id
        self._session: Optional[aiohttp.ClientSession] = None
        self._fpl = None
        self._user = None
        self._authenticated = False
    
    async def __aenter__(self):
        await self._init_session()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()
    
    async def _init_session(self):
        """Initialize the aiohttp session and FPL object."""
        if self._session is None:
            self._session = aiohttp.ClientSession()
        
        if self._fpl is None:
            from fpl import FPL
            self._fpl = FPL(self._session)
    
    async def close(self):
        """Close the session."""
        if self._session:
            await self._session.close()
            self._session = None
            self._fpl = None
            self._user = None
    
    async def login(self, email: Optional[str] = None, password: Optional[str] = None) -> bool:
        """
        Authenticate with FPL using the fpl package.
        
        Returns True if login was successful.
        """
        email = email or self.email
        password = password or self.password
        
        if not email or not password:
            raise ValueError("Email and password are required for login")
        
        await self._init_session()
        
        try:
            logger.info(f"Attempting FPL login with fpl package...")
            await self._fpl.login(email=email, password=password)
            self._authenticated = True
            logger.info("FPL login successful!")
            return True
        except KeyError as e:
            # The fpl package throws KeyError when login fails due to anti-bot measures
            logger.error(f"FPL login blocked (anti-bot protection): {e}")
            self._authenticated = False
            raise Exception(
                "FPL is blocking automated logins. "
                "Please apply transfers manually on the FPL website."
            )
        except Exception as e:
            error_msg = str(e)
            if "state" in error_msg.lower() or "holding" in error_msg.lower():
                logger.error(f"FPL login blocked (anti-bot protection): {e}")
                raise Exception(
                    "FPL is blocking automated logins. "
                    "Please apply transfers manually on the FPL website."
                )
            logger.error(f"FPL login failed: {e}")
            self._authenticated = False
            raise
    
    async def get_user(self, team_id: Optional[int] = None):
        """Get the User object for a team."""
        team_id = team_id or self.team_id
        
        if not team_id:
            raise ValueError("Team ID is required")
        
        await self._init_session()
        
        if not self._authenticated:
            await self.login()
        
        if self._user is None or self._user.id != team_id:
            self._user = await self._fpl.get_user(team_id)
        
        return self._user
    
    async def get_current_gameweek(self) -> int:
        """Get the current gameweek."""
        await self._init_session()
        gameweeks = await self._fpl.get_gameweeks(return_json=True)
        for gw in gameweeks:
            if gw.get("is_current"):
                return gw["id"]
        for gw in gameweeks:
            if gw.get("is_next"):
                return gw["id"]
        return 1
    
    async def get_all_players(self) -> List[Dict[str, Any]]:
        """Get all players."""
        await self._init_session()
        # Use the low-level API to get raw data
        return self._fpl.elements
    
    async def get_team_picks(self, team_id: Optional[int] = None, gameweek: Optional[int] = None):
        """Get the picks for a team."""
        user = await self.get_user(team_id)
        gw = gameweek or await self.get_current_gameweek()
        return await user.get_picks(gw)
    
    async def get_transfers_status(self, team_id: Optional[int] = None) -> Dict[str, Any]:
        """Get transfer status (free transfers, bank, etc.)."""
        user = await self.get_user(team_id)
        return await user.get_transfers_status()
    
    async def make_transfers(
        self,
        players_out: List[int],
        players_in: List[int],
        max_hit: int = 60,
        wildcard: bool = False,
        free_hit: bool = False,
        team_id: Optional[int] = None,
    ) -> FPLTransferResult:
        """
        Make transfers using the fpl package.
        
        Args:
            players_out: List of player IDs to transfer out
            players_in: List of player IDs to transfer in
            max_hit: Maximum hit to take (default 60 = no limit)
            wildcard: Whether to play wildcard chip
            free_hit: Whether to play free hit chip
            team_id: Team ID (uses default if not provided)
        
        Returns:
            FPLTransferResult with status and response
        """
        if len(players_out) != len(players_in):
            return FPLTransferResult(
                success=False,
                message="Number of players out must equal players in",
                error="Mismatched transfer count"
            )
        
        if len(players_out) == 0:
            return FPLTransferResult(
                success=True,
                message="No transfers to make"
            )
        
        try:
            user = await self.get_user(team_id)
            
            logger.info(f"Making transfers via fpl package: OUT={players_out}, IN={players_in}")
            
            response = await user.transfer(
                players_out=players_out,
                players_in=players_in,
                max_hit=max_hit,
                wildcard=wildcard,
                free_hit=free_hit,
            )
            
            logger.info(f"Transfer response: {response}")
            
            return FPLTransferResult(
                success=True,
                message=f"Successfully made {len(players_out)} transfer(s)",
                response=response,
            )
            
        except Exception as e:
            logger.error(f"Transfer failed: {e}")
            return FPLTransferResult(
                success=False,
                message=f"Transfer failed: {str(e)}",
                error=str(e),
            )


# Convenience function to make transfers
async def make_fpl_transfers(
    email: str,
    password: str,
    team_id: int,
    players_out: List[int],
    players_in: List[int],
    max_hit: int = 60,
    wildcard: bool = False,
    free_hit: bool = False,
) -> FPLTransferResult:
    """
    Convenience function to make FPL transfers.
    
    Handles session management automatically.
    """
    async with FPLPackageClient(email=email, password=password, team_id=team_id) as client:
        return await client.make_transfers(
            players_out=players_out,
            players_in=players_in,
            max_hit=max_hit,
            wildcard=wildcard,
            free_hit=free_hit,
        )

