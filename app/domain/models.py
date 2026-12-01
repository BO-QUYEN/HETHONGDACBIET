from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True)
class Account:
    id: UUID
    username: str
    full_name: str
    active: bool
    created_at: datetime
    updated_at: datetime
    last_login_at: datetime | None
    roles: list[str]
    permissions: list[str]
