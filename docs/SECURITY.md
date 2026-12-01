# Bảo mật

- Development khởi tạo `admin/admin` trong môi trường riêng. Production xác thực mật khẩu từ 14 ký tự và từ chối mật khẩu khởi tạo.
- Argon2id băm mật khẩu. Cookie session opaque có HttpOnly, SameSite Strict và Secure cùng tiền tố `__Host-` trên HTTPS. Phiên hết hạn sau 8 giờ. Đăng xuất xóa phiên hiện tại. Đổi mật khẩu thu hồi mọi phiên.
- Mọi POST dùng CSRF token kết hợp kiểm tra Origin khi trình duyệt gửi header. Ứng dụng dùng biểu mẫu cùng origin và mặc định không cấp CORS. CSP và các HTTP security header áp dụng trên toàn ứng dụng.
- Đăng nhập giới hạn 8 yêu cầu mỗi địa chỉ trong 15 phút bằng trạng thái chia sẻ trong PostgreSQL. Nếu chạy sau proxy, chỉ cấu hình tin cậy các địa chỉ của proxy do bên vận hành kiểm soát. Dùng cấu hình `FORWARDED_ALLOW_IPS` của Uvicorn nếu có dải IP tin cậy.
- Quyền kiểm tra theo session và RBAC tại route. Runtime được sửa các trường tài khoản dùng trong giai đoạn này và chỉ đọc/thêm audit. Các thay đổi quyền và trạng thái nằm ngoài quyền của runtime.
- Audit dùng nội dung sự kiện định sẵn và mã yêu cầu. Lỗi kết nối ghi fallback vào nhật ký tiến trình với `persisted=false`. Giao dịch đăng nhập, đăng xuất và cập nhật tài khoản rollback khi bản ghi audit cùng giao dịch thất bại. Vận hành thu thập và theo dõi fallback logs của hosting.
- CSV lọc ô có dấu hiệu công thức và giới hạn mỗi lần xuất 5.000 kết quả. Phân trang 25 bản ghi mỗi trang.
