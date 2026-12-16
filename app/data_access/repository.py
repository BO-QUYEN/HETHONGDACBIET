from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.domain.models import Account


ACCOUNT_COLUMNS = """
    u.id, u.username, u.full_name, u.active, u.created_at, u.updated_at, u.last_login_at,
    array(select ur.role_code from admin_core.user_roles ur join admin_core.roles r on r.code=ur.role_code
          where ur.user_id = u.id and r.is_active order by ur.role_code) as roles,
    array(select distinct rp.permission_code from admin_core.user_roles ur
          join admin_core.role_permissions rp using (role_code) join admin_core.roles r on r.code=ur.role_code
          where ur.user_id = u.id and r.is_active) as permissions,
    array(select id from granted where user_id = u.id or code = 'maxtool') as menu_ids,
    array(select code from granted where user_id = u.id or code = 'maxtool') as menu_codes
"""


class Repository:
    def __init__(self, database_url):
        self.pool = ConnectionPool(database_url, min_size=1, max_size=5, timeout=4,
                                   kwargs={"row_factory": dict_row, "connect_timeout": 4},
                                   configure=self.configure_connection, open=False)

    @staticmethod
    def configure_connection(db):
        db.execute("set statement_timeout = '8s'")
        db.execute("set timezone = 'UTC'")
        db.commit()

    def transaction(self):
        return self.pool.connection()

    def healthy(self):
        with self.transaction() as db:
            db.execute("select id from admin_core.users limit 1")

    def admin_initialized(self):
        with self.transaction() as db:
            return db.execute("select id from admin_core.users where username = 'admin'").fetchone() is not None

    def session_account(self, token_hash):
        with self.transaction() as db:
            row = db.execute(f"""
                with recursive visible as (
                    select id, code from admin_core.menus where parent_id is null and is_active
                    union all
                    select m.id, m.code from admin_core.menus m join visible v on m.parent_id = v.id
                    where m.is_active
                ), granted as (
                    select distinct v.id, v.code, ur.user_id from visible v
                    left join admin_core.role_menus rm on rm.menu_id = v.id
                    left join admin_core.roles r on r.code=rm.role_code and r.is_active
                    left join admin_core.user_roles ur on ur.role_code=r.code
                )
                select {ACCOUNT_COLUMNS} from admin_core.sessions s
                join admin_core.users u on s.user_id = u.id
                where s.token_hash = %s and s.expires_at > now() and u.active
            """, (token_hash,)).fetchone()
        return Account(**row) if row else None

    def menu_rows(self, db=None):
        if db is None:
            with self.transaction() as connection:
                return self.menu_rows(connection)
        return db.execute("""
            select m.*, array(select role_code from admin_core.role_menus where menu_id=m.id order by role_code) as role_codes
            from admin_core.menus m order by sort_order, id
        """).fetchall()

    def credentials(self, db, username):
        return db.execute("""
            select id, username, active, password_hash from admin_core.users
            where username = %s for update
        """, (username,)).fetchone()

    def increment_attempts(self, db, client):
        return db.execute("""
            insert into admin_core.login_limits (client, attempts, window_start)
            values (%s, 1, now())
            on conflict (client) do update set
                attempts = case when login_limits.window_start < now() - interval '15 minutes'
                    then 1 else least(login_limits.attempts + 1, 100) end,
                window_start = case when login_limits.window_start < now() - interval '15 minutes'
                    then now() else login_limits.window_start end
            returning attempts
        """, (client,)).fetchone()["attempts"]

    def start_session(self, db, user_id, token_hash):
        db.execute("delete from admin_core.sessions where user_id = %s and expires_at <= now()", (user_id,))
        db.execute("insert into admin_core.sessions values (%s, %s, now() + interval '8 hours')",
                   (token_hash, user_id))
        db.execute("update admin_core.users set last_login_at = now() where id = %s", (user_id,))

    def end_session(self, db, token_hash):
        db.execute("delete from admin_core.sessions where token_hash = %s", (token_hash,))

    def update_name(self, db, account, name):
        db.execute("update admin_core.users set full_name = %s, updated_at = now() where id = %s",
                   (name, account.id))

    def update_password(self, db, account, password_hash):
        db.execute("update admin_core.users set password_hash = %s, updated_at = now() where id = %s",
                   (password_hash, account.id))
        db.execute("delete from admin_core.sessions where user_id = %s", (account.id,))

    def audit(self, db, user_id, username, module, action, description, result, severity, request_id,
              target=None, before=None, after=None):
        db.execute("""
            insert into admin_core.audit_logs
            (user_id, username, module, action, description, result, severity, request_id,
             target, before_state, after_state)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (user_id, username, module, action, description, result, severity, request_id,
              target, Jsonb(before) if before is not None else None, Jsonb(after) if after is not None else None))

    def audit_page(self, filters, limit, offset=0):
        clauses = []
        values = []
        for key, operator in (
            ("username", "lower(username) = lower(%s)"), ("module", "module = %s"),
            ("action", "action = %s"), ("result", "result = %s"), ("severity", "severity = %s"),
            ("start", "occurred_at >= %s"), ("end", "occurred_at < %s"),
            ("q", "strpos(lower(concat_ws(' ', username, module, action, description)), lower(%s)) > 0"),
        ):
            if key in filters:
                clauses.append(operator)
                values.append(filters[key])
        where = " and ".join(clauses) or "true"
        with self.transaction() as db:
            return db.execute(f"""
                select * from admin_core.audit_logs where {where}
                order by occurred_at desc, id desc limit %s offset %s
            """, [*values, limit, offset]).fetchall()

    def audit_detail(self, event_id):
        with self.transaction() as db:
            return db.execute("select * from admin_core.audit_logs where id = %s", (event_id,)).fetchone()

    def dashboard_stats(self):
        with self.transaction() as db:
            return db.execute("""
                select count(*) as activity,
                    count(*) filter (where action = 'login' and result = 'success') as logins
                from admin_core.audit_logs
            """).fetchone()
