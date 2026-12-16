import re

from app.core.security import hasher, strong_password


def change_user(db, user_id, operation, username, name, password):
    db.execute("select pg_advisory_xact_lock(601632)")
    if operation == "create":
        username = username.strip().lower()
        if not re.fullmatch(r"[a-z0-9_.-]{3,64}", username) or not name.strip():
            raise ValueError("Tên đăng nhập hoặc họ tên không hợp lệ.")
        if not strong_password(password, username):
            raise ValueError("Mật khẩu không đạt chính sách bảo mật.")
        row = db.execute("""
            insert into admin_core.users(username,full_name,password_hash) values (%s,%s,%s)
            on conflict (username) do nothing returning username,full_name,active
        """, (username, name.strip(), hasher.hash(password))).fetchone()
        if not row:
            raise ValueError("Tên đăng nhập đã tồn tại.")
        return "create", username, None, row
    before = db.execute("""
        select username,full_name,active from admin_core.users where id=%s for update
    """, (user_id,)).fetchone()
    if not before:
        raise ValueError("Không tìm thấy tài khoản.")
    username = before["username"]
    protected = username == "admin" or db.execute("""
        select 1 from admin_core.user_roles where user_id=%s and role_code='super_admin'
    """, (user_id,)).fetchone()
    if protected and operation in {"delete", "lock", "reset"}:
        raise ValueError("Tài khoản Super Admin được bảo vệ.")
    if operation == "delete":
        db.execute("delete from admin_core.users where id=%s", (user_id,))
        return "delete", username, before, None
    if operation == "name" and name.strip():
        db.execute("update admin_core.users set full_name=%s,updated_at=now() where id=%s", (name.strip(), user_id))
    elif operation in {"lock", "unlock"}:
        db.execute("update admin_core.users set active=%s,updated_at=now() where id=%s", (operation == "unlock", user_id))
    elif operation == "reset":
        if not strong_password(password, username):
            raise ValueError("Mật khẩu không đạt chính sách bảo mật.")
        db.execute("update admin_core.users set password_hash=%s,updated_at=now() where id=%s",
                   (hasher.hash(password), user_id))
    elif operation != "revoke":
        raise ValueError("Thao tác hoặc họ tên không hợp lệ.")
    if operation in {"lock", "reset", "revoke"}:
        db.execute("delete from admin_core.sessions where user_id=%s", (user_id,))
    after = db.execute("select username,full_name,active from admin_core.users where id=%s", (user_id,)).fetchone()
    action = {"reset": "password_reset", "revoke": "session_revoke",
              "lock": "account_lock", "unlock": "account_unlock"}.get(operation, "update")
    return action, username, before, after
