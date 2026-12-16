from dataclasses import dataclass, field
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
    menu_ids: list[int] = field(default_factory=list)
    menu_codes: list[str] = field(default_factory=list)
