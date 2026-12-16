from uuid import uuid4


def groups(db):
    return db.execute("""
        select r.*, array(select menu_id from admin_core.role_menus where role_code=r.code) as menus,
          array(select u.username from admin_core.user_roles ur join admin_core.users u on u.id=ur.user_id
                where ur.role_code=r.code order by u.username) as members
        from admin_core.roles r order by r.name, r.code
    """).fetchall()


def save_group(db, code, name, description, active, menus, delete):
    db.execute("select pg_advisory_xact_lock(601632)")
    if code == "super_admin":
        raise ValueError("Nhóm Super Admin được bảo vệ.")
    if code and not db.execute("select 1 from admin_core.roles where code=%s", (code,)).fetchone():
        raise ValueError("Không tìm thấy nhóm quyền.")
    if delete:
        if not code:
            raise ValueError("Thiếu nhóm quyền cần xóa.")
        db.execute("delete from admin_core.user_roles where role_code=%s", (code,))
        db.execute("delete from admin_core.role_permissions where role_code=%s", (code,))
        db.execute("delete from admin_core.roles where code=%s", (code,))
        return code
    if not name.strip():
        raise ValueError("Nhập tên nhóm quyền.")
    if db.execute("select 1 from admin_core.roles where lower(name)=lower(%s) and code<>%s",
                  (name.strip(), code)).fetchone():
        raise ValueError("Tên nhóm quyền đã tồn tại.")
    if code:
        db.execute("update admin_core.roles set name=%s,description=%s,is_active=%s,updated_at=now() where code=%s",
                   (name.strip(), description, active, code))
    else:
        code = uuid4().hex
        db.execute("insert into admin_core.roles(code,name,description,is_active) values (%s,%s,%s,%s)",
                   (code, name.strip(), description, active))
    db.execute("delete from admin_core.role_menus where role_code=%s", (code,))
    db.execute("""
        insert into admin_core.role_menus(role_code,menu_id)
        select %s,id from admin_core.menus where id=any(%s) and node_type='page'
          and code not in ('catalog','roles','assignments','system_logs')
    """, (code, menus))
    return code


def accounts(db):
    return db.execute("""
        select u.id,u.username,u.full_name,u.active,u.last_login_at,
          array(select role_code from admin_core.user_roles where user_id=u.id order by role_code) as groups
        from admin_core.users u order by u.username
    """).fetchall()


def assign_groups(db, users, codes, mode):
    db.execute("select pg_advisory_xact_lock(601632)")
    if not users or mode not in {"add", "remove", "replace"} or "super_admin" in codes:
        raise ValueError("Cấu hình phân quyền không hợp lệ.")
    members = db.execute("select id from admin_core.users where id=any(%s) for update", (users,)).fetchall()
    if len(members) != len(set(users)):
        raise ValueError("Một tài khoản đã bị xóa.")
    if mode != "remove":
        active = db.execute("select code from admin_core.roles where is_active and code=any(%s)", (codes,)).fetchall()
        if len(active) != len(set(codes)):
            raise ValueError("Chỉ có thể gán nhóm quyền đang hoạt động.")
    if mode == "replace":
        db.execute("delete from admin_core.user_roles where user_id=any(%s) and role_code<>'super_admin'", (users,))
    if mode == "remove":
        db.execute("delete from admin_core.user_roles where user_id=any(%s) and role_code=any(%s)", (users, codes))
    else:
        db.execute("""
            insert into admin_core.user_roles(user_id,role_code)
            select u.id,r.code from admin_core.users u cross join admin_core.roles r
            where u.id=any(%s) and r.code=any(%s)
            on conflict do nothing
        """, (users, codes))
