import argparse
import getpass
import os

import psycopg

from app.core.security import hasher, strong_password
from app.settings import Settings, verify_full


def initialize(settings, rotate=False):
    dsn = os.environ["MIGRATION_DATABASE_URL"]
    if settings.environment == "production" and not verify_full(dsn):
        raise SystemExit("MIGRATION_DATABASE_URL yêu cầu sslmode=verify-full trên production")
    with psycopg.connect(dsn) as db:
        db.execute("select pg_advisory_xact_lock(1719051722)")
        row = db.execute("select id from admin_core.users where username = 'admin' for update").fetchone()
        if row and not rotate:
            print("Tài khoản admin đã tồn tại.")
            return
        if rotate and not row:
            raise SystemExit("Chưa có tài khoản admin để đổi mật khẩu")
        if rotate or settings.environment == "production":
            password = os.getenv("ADMIN_INITIAL_PASSWORD") or getpass.getpass("Mật khẩu Admin: ")
            if not strong_password(password, "admin"):
                raise SystemExit("Mật khẩu phải có 14–128 ký tự, ít nhất 6 ký tự khác nhau và tránh tên admin")
        else:
            password = "admin"
        if row:
            db.execute("update admin_core.users set password_hash = %s, updated_at = now() where id = %s",
                       (hasher.hash(password), row[0]))
            db.execute("delete from admin_core.sessions where user_id = %s", (row[0],))
            db.execute("""
                insert into admin_core.audit_logs
                    (user_id, username, module, action, description, result, severity, request_id)
                values (%s, 'admin', 'account', 'password_change', 'Đổi mật khẩu bằng công cụ quản trị',
                        'success', 'warning', gen_random_uuid())
            """, (row[0],))
        else:
            row = db.execute("""
                insert into admin_core.users (username, full_name, password_hash)
                values ('admin', 'Quản trị viên', %s) returning id
            """, (hasher.hash(password),)).fetchone()
            db.execute("insert into admin_core.user_roles values (%s, 'super_admin')", (row[0],))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rotate-admin", action="store_true")
    initialize(Settings.from_env(), parser.parse_args().rotate_admin)
