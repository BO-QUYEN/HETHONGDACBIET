from dataclasses import dataclass


@dataclass(frozen=True)
class Section:
    path: str
    title: str
    icon: str
    permission: str
    group: str = ""


DASHBOARD = Section("/", "Tổng quan", "dashboard", "dashboard.read")
AUDIT = Section("/audit", "Nhật ký sử dụng", "audit", "audit.read")
ACCOUNT = Section("/account", "Tài khoản", "users", "account.manage", "Quản trị hệ thống")
EOFFICE = Section("/browser/eoffice", "Quản lý văn bản", "audit", "browser.eoffice", "Trình duyệt")
MAXTOOL = Section("/maxtool", "Max tool", "audit", "")
MAXTOOL_UPLOAD = "maxtool.upload"
CATALOG = Section("/system/catalog", "Danh mục", "audit", "catalog")
ROLES = Section("/system/roles", "Nhóm quyền", "shield", "roles")
ASSIGNMENTS = Section("/system/assignments", "Phân quyền", "users", "assignments")
SYSTEM_LOGS = Section("/system/logs", "Nhật ký hệ thống", "audit", "system_logs")
MENU_ACCESS = {"dashboard.read": "dashboard", "audit.read": "audit",
               "account.manage": "account", "browser.eoffice": "eoffice",
               "maxtool": "maxtool", "catalog": "catalog"}
LEGACY_OPERATIONS = {"audit.export": "audit", MAXTOOL_UPLOAD: "maxtool"}


def allowed(account, permission):
    if not account:
        return False
    if not permission or "super_admin" in account.roles:
        return True
    if permission in LEGACY_OPERATIONS:
        return permission in account.permissions and LEGACY_OPERATIONS[permission] in account.menu_codes
    return MENU_ACCESS.get(permission) in account.menu_codes
