import re
from dataclasses import dataclass
from secrets import token_urlsafe
from uuid import UUID

from app.core.security import digest, strong_password, verify


@dataclass(frozen=True)
class Actor:
    id: UUID
    username: str


class AuthService:
    def __init__(self, repository, audit, production):
        self.repository = repository
        self.audit = audit
        self.production = production

    def account(self, token):
        return self.repository.session_account(digest(token)) if len(token) == 43 else None

    def login(self, username, password, client, request_id, previous_token):
        username = username.strip().lower()
        with self.repository.transaction() as db:
            attempts = self.repository.increment_attempts(db, client)
            if attempts > 8:
                if attempts == 9:
                    self.audit.record(request_id, "auth", "rate_limit", db=db,
                                      result="failure", severity="warning")
                return None, 429
            row = self.repository.credentials(db, username) if re.fullmatch(r"[a-z0-9_.-]{3,64}", username) else None
            actor = Actor(row["id"], row["username"]) if row else None
            valid = len(password) <= 128 and verify(row["password_hash"] if row else None, password)
            compliant = not self.production or strong_password(password, username)
            if not (valid and row and row["active"] and compliant):
                self.audit.record(request_id, "auth", "login", actor, db=db, result="failure", severity="warning")
                return None, 401
            if len(previous_token) == 43:
                self.repository.end_session(db, digest(previous_token))
            token = token_urlsafe(32)
            self.repository.start_session(db, row["id"], digest(token))
            self.audit.record(request_id, "auth", "login", actor, db=db)
        return token, 200

    def logout(self, account, token, request_id):
        with self.repository.transaction() as db:
            self.repository.end_session(db, digest(token))
            self.audit.record(request_id, "auth", "logout", account, db=db)
