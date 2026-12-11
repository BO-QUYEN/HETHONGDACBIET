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
ACCOUNT = Section("/account", "Cấu hình tài khoản", "users", "account.manage", "Quản trị hệ thống")
EOFFICE = Section("/browser/eoffice", "Quản lý văn bản", "audit", "browser.eoffice", "Trình duyệt")
MAXTOOL = Section("/maxtool", "Max tool", "audit", "")
MAXTOOL_UPLOAD = "maxtool.upload"
MENU = (DASHBOARD, AUDIT, ACCOUNT, EOFFICE, MAXTOOL)


def allowed(account, permission):
    return bool(account and (not permission or permission in account.permissions))
