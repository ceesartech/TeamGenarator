"""
In-memory account credentials store.

For production, this should be replaced with encrypted storage
(e.g., AWS Secrets Manager, encrypted cookies, or secure session storage).
"""

import logging
from typing import Optional
from dataclasses import dataclass
from datetime import datetime, timedelta
import hashlib
import secrets

logger = logging.getLogger(__name__)


@dataclass
class AccountCredentials:
    """Stored account credentials."""
    email: str
    password: str
    team_id: int
    created_at: datetime
    session_token: str
    

@dataclass
class AccountSession:
    """Active session with FPL API."""
    team_id: int
    session_cookies: dict
    created_at: datetime
    expires_at: datetime


class AccountStore:
    """
    In-memory store for FPL account credentials.
    
    In production, replace this with:
    - AWS Secrets Manager for credentials
    - Redis/DynamoDB for sessions
    - Encrypted cookies for client-side storage
    """
    
    def __init__(self):
        # session_token -> AccountCredentials
        self._credentials: dict[str, AccountCredentials] = {}
        # session_token -> AccountSession
        self._sessions: dict[str, AccountSession] = {}
        # Session validity duration
        self._session_duration = timedelta(hours=24)
        
    def _generate_session_token(self) -> str:
        """Generate a secure session token."""
        return secrets.token_urlsafe(32)
    
    def _hash_password(self, password: str) -> str:
        """Hash password for logging (never log actual password)."""
        return hashlib.sha256(password.encode()).hexdigest()[:8]
    
    def store_credentials(
        self,
        email: str,
        password: str,
        team_id: int
    ) -> str:
        """
        Store FPL credentials and return a session token.
        
        Returns:
            Session token to use for future requests.
        """
        session_token = self._generate_session_token()
        
        self._credentials[session_token] = AccountCredentials(
            email=email,
            password=password,
            team_id=team_id,
            created_at=datetime.utcnow(),
            session_token=session_token
        )
        
        logger.info(
            f"Stored credentials for team {team_id} "
            f"(email: {email[:3]}***@***, password: {self._hash_password(password)}...)"
        )
        
        return session_token
    
    def get_credentials(self, session_token: str) -> Optional[AccountCredentials]:
        """Get stored credentials by session token."""
        return self._credentials.get(session_token)
    
    def update_credentials(
        self,
        session_token: str,
        email: Optional[str] = None,
        password: Optional[str] = None,
        team_id: Optional[int] = None
    ) -> bool:
        """Update stored credentials."""
        creds = self._credentials.get(session_token)
        if not creds:
            return False
            
        if email:
            creds.email = email
        if password:
            creds.password = password
        if team_id:
            creds.team_id = team_id
            
        # Clear any cached session since credentials changed
        if session_token in self._sessions:
            del self._sessions[session_token]
            
        return True
    
    def remove_credentials(self, session_token: str) -> bool:
        """Remove stored credentials."""
        if session_token in self._credentials:
            del self._credentials[session_token]
            if session_token in self._sessions:
                del self._sessions[session_token]
            return True
        return False
    
    def store_session(
        self,
        session_token: str,
        team_id: int,
        session_cookies: dict
    ) -> None:
        """Store an active FPL API session."""
        self._sessions[session_token] = AccountSession(
            team_id=team_id,
            session_cookies=session_cookies,
            created_at=datetime.utcnow(),
            expires_at=datetime.utcnow() + self._session_duration
        )
        
    def get_session(self, session_token: str) -> Optional[AccountSession]:
        """Get an active session if not expired."""
        session = self._sessions.get(session_token)
        if session and session.expires_at > datetime.utcnow():
            return session
        elif session:
            # Expired, remove it
            del self._sessions[session_token]
        return None
    
    def clear_expired_sessions(self) -> int:
        """Clear all expired sessions. Returns count of cleared sessions."""
        now = datetime.utcnow()
        expired = [
            token for token, session in self._sessions.items()
            if session.expires_at <= now
        ]
        for token in expired:
            del self._sessions[token]
        return len(expired)


# Global instance
account_store = AccountStore()

