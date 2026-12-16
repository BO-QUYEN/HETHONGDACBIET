from datetime import datetime, UTC

from app.application.permissions import allowed


class DashboardService:
    def __init__(self, repository):
        self.repository = repository

    def overview(self, account):
        can_read = allowed(account, "audit.read")
        return {
            "now": datetime.now(UTC),
            "stats": self.repository.dashboard_stats() if can_read else None,
            "recent": self.repository.audit_page({}, 5) if can_read else [],
        }
