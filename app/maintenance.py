"""Run daily with a migration/maintenance connection in a private job."""
import os

import psycopg

from app.settings import Settings, verify_full


def main():
    settings = Settings.from_env()
    dsn = os.environ["MIGRATION_DATABASE_URL"]
    if settings.environment == "production" and not verify_full(dsn):
        raise SystemExit("MIGRATION_DATABASE_URL yêu cầu sslmode=verify-full trên production")
    with psycopg.connect(dsn) as db:
        db.execute("delete from admin_core.sessions where expires_at < now()")
        db.execute("delete from admin_core.login_limits where window_start < now() - interval '1 day'")
        while True:
            batch = db.execute("""
                delete from admin_core.audit_logs where id in (
                    select id from admin_core.audit_logs
                    where occurred_at < now() - interval '180 days'
                    order by occurred_at limit 5000
                )
            """)
            db.commit()
            if batch.rowcount < 5000:
                break


if __name__ == "__main__":
    main()
