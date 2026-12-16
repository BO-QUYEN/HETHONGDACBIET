import re
from unicodedata import normalize
from uuid import uuid4


def catalog_tree(rows, menu_ids=None):
    branches = {}
    for row in rows:
        if menu_ids is not None and not row["is_active"]:
            continue
        node = {**row, "children": [], "link": row["node_type"] == "page"
                and (menu_ids is None or row["id"] in menu_ids)}
        branches.setdefault(row["parent_id"], []).append(node)

    def expand(parent):
        tree = []
        for node in branches.get(parent, ()):
            node["children"] = expand(node["id"])
            if menu_ids is None or node["link"] or node["children"]:
                tree.append(node)
        return tree

    return expand(None)


def create_node(db, name, kind, parent_id, path, icon, sort_order, active):
    if not name.strip() or kind not in {"page", "folder"}:
        raise ValueError("Tên hoặc loại chức năng không hợp lệ.")
    if icon not in {"dashboard", "users", "shield", "audit"}:
        raise ValueError("Biểu tượng không hợp lệ.")
    db.execute("select pg_advisory_xact_lock(601632)")
    if parent_id and not db.execute(
        "select id from admin_core.menus where id=%s and node_type='folder'", (parent_id,)
    ).fetchone():
        raise ValueError("Danh mục cha phải là thư mục đang tồn tại.")
    if kind == "folder":
        path = None
    else:
        ascii_name = normalize("NFKD", name.lower().replace("đ", "d")).encode("ascii", "ignore").decode()
        slug = re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-")[:110] or "chuc-nang"
        if not path:
            path = f"/pages/{slug}"
            index = 2
            while db.execute("select 1 from admin_core.menus where path=%s", (path,)).fetchone():
                path = f"/pages/{slug}-{index}"
                index += 1
        if not re.fullmatch(r"/pages/[a-z0-9][a-z0-9-]{0,119}", path):
            raise ValueError("Đường dẫn trang động phải có dạng /pages/ten-trang.")
        if db.execute("select 1 from admin_core.menus where path=%s", (path,)).fetchone():
            raise ValueError("Đường dẫn đã tồn tại.")
    return db.execute("""
        insert into admin_core.menus(parent_id, code, name, icon, path, node_type, sort_order, is_active)
        values (%s,%s,%s,%s,%s,%s,%s,%s) returning id
    """, (parent_id or None, uuid4().hex, name.strip(), icon, path, kind, sort_order, active)).fetchone()["id"]


def change_node(db, node_id, operation, name, parent, path, icon, order, active):
    db.execute("select pg_advisory_xact_lock(601632)")
    rows = db.execute("select * from admin_core.menus").fetchall()
    nodes = {row["id"]: row for row in rows}
    node = nodes.get(node_id)
    if not node:
        raise ValueError("Không tìm thấy chức năng.")
    if operation in {"branch", "promote"}:
        if node["protected"]:
            raise ValueError("Chức năng hệ thống được bảo vệ.")
        if operation == "promote":
            db.execute("update admin_core.menus set parent_id=%s,updated_at=now() where parent_id=%s",
                       (node["parent_id"], node_id))
        else:
            def remove_children(key):
                for child in rows:
                    if child["parent_id"] == key:
                        if child["protected"]:
                            raise ValueError("Nhánh chứa chức năng hệ thống được bảo vệ.")
                        remove_children(child["id"])
                        db.execute("delete from admin_core.menus where id=%s", (child["id"],))
            remove_children(node_id)
        db.execute("delete from admin_core.menus where id=%s", (node_id,))
        return "delete"
    if operation != "save" or not name.strip() or icon not in {"dashboard", "users", "shield", "audit"}:
        raise ValueError("Cấu hình chức năng không hợp lệ.")
    if node["protected"]:
        parent, path, active = node["parent_id"], node["path"], node["is_active"]
    elif node["node_type"] == "folder":
        path = None
    elif not re.fullmatch(r"/pages/[a-z0-9][a-z0-9-]{0,119}", path or ""):
        raise ValueError("Đường dẫn trang động phải có dạng /pages/ten-trang.")
    if path and any(row["path"] == path and row["id"] != node_id for row in rows):
        raise ValueError("Đường dẫn đã tồn tại.")
    if parent and (parent not in nodes or nodes[parent]["node_type"] != "folder"):
        raise ValueError("Danh mục cha không hợp lệ.")
    ancestor = parent
    while ancestor:
        if ancestor == node_id:
            raise ValueError("Không thể chuyển nhánh vào chính nó hoặc danh mục con.")
        ancestor = nodes[ancestor]["parent_id"]
    db.execute("""
        update admin_core.menus set name=%s,parent_id=%s,path=%s,icon=%s,
            sort_order=%s,is_active=%s,updated_at=now() where id=%s
    """, (name.strip(), parent or None, path, icon, order, active, node_id))
    return "update"


