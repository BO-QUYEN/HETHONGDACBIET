from app.core.security import hasher, strong_password, verify


class AccountService:
    def __init__(self, repository, audit):
        self.repository = repository
        self.audit = audit

    def update_name(self, account, full_name, request_id):
        full_name = full_name.strip()
        if not 1 <= len(full_name) <= 120:
            return "Họ tên phải có từ 1 đến 120 ký tự."
        with self.repository.transaction() as db:
            self.repository.update_name(db, account, full_name)
            self.audit.record(request_id, "account", "profile_update", account, db=db)

    def change_password(self, account, current, new, confirmation, request_id):
        if new != confirmation:
            return "Xác nhận mật khẩu chưa khớp."
        if not strong_password(new, account.username) or new == current:
            return "Hãy chọn mật khẩu khác, dài 14–128 ký tự, có ít nhất 6 ký tự khác nhau và tránh tên đăng nhập."
        with self.repository.transaction() as db:
            row = self.repository.credentials(db, account.username)
            if not row or not row["active"] or len(current) > 128 or not verify(row["password_hash"], current):
                self.audit.record(request_id, "account", "password_change", account, db=db,
                                  result="failure", severity="warning")
                return "Mật khẩu hiện tại chưa đúng."
            self.repository.update_password(db, account, hasher.hash(new))
            self.audit.record(request_id, "account", "password_change", account, db=db)
