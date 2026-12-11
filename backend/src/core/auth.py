import asyncio
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from src.config import cfg
from src.core.db.repositories.access import AccessRepository
from src.core.workspace import WorkspaceContext


class InvalidCredentialsError(Exception):
    pass


class LoginLimitedError(Exception):
    pass


@dataclass(frozen=True)
class SessionTokens:
    session: str
    csrf: str


class PasswordHasher:
    @staticmethod
    def hash(password: str, salt: str | None = None) -> str:
        salt = salt or secrets.token_hex(16)
        digest = hashlib.scrypt(
            password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1
        ).hex()
        return f"scrypt${salt}${digest}"

    @staticmethod
    def verify(password: str, encoded: str) -> bool:
        try:
            algorithm, salt, _ = encoded.split("$")
            return algorithm == "scrypt" and hmac.compare_digest(
                PasswordHasher.hash(password, salt), encoded
            )
        except ValueError, TypeError:
            return False


class AuthService:
    def __init__(self, repository: AccessRepository) -> None:
        self._repository = repository
        self._dummy_hash = PasswordHasher.hash(secrets.token_urlsafe(32))

    @staticmethod
    def digest(value: str) -> str:
        return hashlib.sha256(value.encode()).hexdigest()

    async def login(self, username: str, password: str, client: str) -> SessionTokens:
        username = username.strip().lower()
        allowed = await self._repository.allow_login(
            [
                (self.digest(f"ip:{client}"), cfg.auth.login_ip_attempts),
                (self.digest(f"user:{username}"), cfg.auth.login_attempts),
            ],
            cfg.auth.login_window_seconds,
        )
        if not allowed:
            raise LoginLimitedError
        account = await self._repository.account_by_name(username)
        valid = await asyncio.to_thread(
            PasswordHasher.verify, password, account.password_hash if account else self._dummy_hash
        )
        if not valid or account is None or not account.is_active:
            raise InvalidCredentialsError
        tokens = SessionTokens(secrets.token_urlsafe(32), secrets.token_urlsafe(32))
        await self._repository.create_session(
            account.id,
            self.digest(tokens.session),
            self.digest(tokens.csrf),
            datetime.now(UTC) + timedelta(hours=cfg.auth.session_hours),
        )
        return tokens

    async def authenticate(self, token: str, csrf: str | None = None) -> WorkspaceContext | None:
        if not token or len(token) > 256:
            return None
        result = await self._repository.session_account(self.digest(token), datetime.now(UTC))
        if result is None:
            return None
        session, account = result
        if csrf is not None and not hmac.compare_digest(session.csrf_hash, self.digest(csrf)):
            return None
        simulation_at = account.simulation_at
        if csrf is not None and simulation_at is not None:
            simulation_at = await self._repository.advance_clock(account.id)
        return WorkspaceContext(
            user_id=account.id,
            workspace_id=account.workspace_id,
            username=account.username,
            simulation_at=simulation_at,
            example_slug=account.example_slug,
        )

    async def logout(self, token: str) -> None:
        await self._repository.delete_session(self.digest(token))
