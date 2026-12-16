import csv
import io
import logging
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from psycopg import Error
from psycopg_pool import PoolTimeout

ZONE = ZoneInfo("Asia/Ho_Chi_Minh")
log = logging.getLogger("uvicorn.error")

EVENTS = {
    "login": "Đăng nhập", "logout": "Đăng xuất", "access": "Truy cập phân hệ",
    "password_change": "Đổi mật khẩu", "profile_update": "Cập nhật tài khoản",
    "settings_update": "Cập nhật cấu hình", "denied": "Truy cập bị từ chối",
    "create": "Thêm dữ liệu", "update": "Cập nhật dữ liệu", "delete": "Xóa dữ liệu",
    "database_error": "Lỗi cơ sở dữ liệu", "system_error": "Lỗi hệ thống",
    "rate_limit": "Giới hạn đăng nhập", "export": "Xuất nhật ký", "download": "Tải tệp",
    "account_lock": "Khóa tài khoản", "account_unlock": "Mở khóa tài khoản",
    "session_revoke": "Buộc đăng xuất", "password_reset": "Đặt lại mật khẩu",
    "menu_move": "Di chuyển chức năng", "role_copy": "Nhân bản nhóm quyền",
    "role_assign": "Gán nhóm quyền", "role_revoke": "Thu hồi nhóm quyền",
    "role_replace": "Thay thế nhóm quyền",
}
MODULES = {"auth": "Đăng nhập", "dashboard": "Tổng quan", "audit": "Nhật ký sử dụng",
           "account": "Tài khoản", "system": "Hệ thống", "browser": "Trình duyệt",
           "maxtool": "Max tool"}
RESULTS = {"success": "Thành công", "failure": "Thất bại"}
SEVERITIES = {"info": "Thông tin", "warning": "Cảnh báo", "error": "Lỗi"}
FILTER_CHOICES = {"module": MODULES, "action": EVENTS, "result": RESULTS, "severity": SEVERITIES}


def local_time(value):
    return value.astimezone(ZONE).strftime("%d/%m/%Y %H:%M:%S") if value else "—"


def audit_filters(params):
    filters = {key: params[key] for key, choices in FILTER_CHOICES.items() if params.get(key) in choices}
    for key in ("q", "username"):
        value = params.get(key, "").strip()[:120]
        if value:
            filters[key] = value
    for key in ("start", "end"):
        raw = params.get(key)
        if raw:
            day = date.fromisoformat(raw)
            filters[key] = datetime.combine(day, time.min, ZONE)
    if "end" in filters:
        filters["end"] += timedelta(days=1)
    if "start" in filters and "end" in filters and filters["start"] >= filters["end"]:
        raise ValueError("Khoảng thời gian không hợp lệ.")
    return filters


def safe_cell(value):
    text = str(value or "")
    if text.startswith(("\t", "\r", "\n")) or text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


class AuditLogService:
    def __init__(self, repository):
        self.repository = repository

    def record(self, request_id, module, action, account=None, *, db=None,
               result="success", severity="info", target=None, before=None, after=None):
        actor_id = account.id if account else None
        username = account.username if account else None
        values = (actor_id, username, module, action, EVENTS[action], result, severity, request_id,
                  target, before, after)
        if db is not None:
            self.repository.audit(db, *values)
            return True
        try:
            with self.repository.transaction() as connection:
                self.repository.audit(connection, *values)
        except (Error, PoolTimeout):
            self.fallback(request_id, module, action, result)
            return False
        return True

    @staticmethod
    def fallback(request_id, module, action, result):
        log.warning("audit_fallback request_id=%s module=%s action=%s result=%s persisted=false",
                    request_id, module, action, result)

    def page(self, filters, page):
        rows = self.repository.audit_page(filters, 26, (page - 1) * 25)
        return rows[:25], len(rows) > 25

    def detail(self, event_id):
        return self.repository.audit_detail(event_id)

    def export(self, filters):
        rows = self.repository.audit_page(filters, 5001)
        if len(rows) > 5000:
            raise ValueError("Có hơn 5.000 kết quả. Hãy thu hẹp khoảng thời gian để xuất CSV.")
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(("ID", "Tài khoản", "Thời gian (Việt Nam)", "Phân hệ", "Hành động",
                         "Nội dung", "Kết quả", "Mức độ", "Request ID"))
        for row in rows:
            writer.writerow(map(safe_cell, (
                row["id"], row["username"], local_time(row["occurred_at"]),
                MODULES.get(row["module"], row["module"]), EVENTS.get(row["action"], row["action"]),
                row["description"], RESULTS[row["result"]], SEVERITIES[row["severity"]], row["request_id"],
            )))
        return "\ufeff" + output.getvalue()
