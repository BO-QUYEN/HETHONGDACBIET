# Cơ sở dữ liệu

Supabase PostgreSQL lưu dữ liệu trong schema riêng `admin_core`. Các bảng người dùng, vai trò, quyền và hai bảng ánh xạ hỗ trợ RBAC. Session lưu SHA-256 của token ngẫu nhiên. Audit lưu dấu thời gian `timestamptz` và hiển thị giờ Việt Nam. Các bảng có RLS và quyền SQL riêng. Chỉ role backend có chính sách truy cập tương ứng.

## Thiết lập

1. Tạo hoặc chọn project Supabase dành cho môi trường cần cấu hình. Giữ `admin_core` ngoài danh sách schema của Data API.
2. Lấy kết nối quản trị từ **Connect**. Chọn kết nối trực tiếp khi có IPv6 hoặc Session pooler khi cần IPv4. Dùng TLS xác minh chứng chỉ khi nối tới Supabase.
3. Chạy các migration theo thứ tự bằng kết nối quản trị. Đối với thiết lập đầu tiên bằng psql, dùng `psql -v ON_ERROR_STOP=1 -f supabase/migrations/20261201000000_foundation.sql` với kết nối cấu hình qua biến libpq hoặc service file. Nếu dùng quy trình migration của Supabase CLI, dùng cùng quy trình cho các lần cập nhật tiếp theo.
4. Trong phiên psql quản trị, tạo role đăng nhập riêng và đặt mật khẩu qua lệnh tương tác.

```sql
create role admin_web login in role admin_app;
\password admin_web
```

5. Cấu hình `DATABASE_URL` bằng kết nối role `admin_web`. Với Session pooler của Supabase, username dùng dạng `admin_web.<project-ref>`. Encode phần mật khẩu khi đặt trong URI. Giữ kết nối quản trị riêng trong `MIGRATION_DATABASE_URL` cho công cụ khởi tạo và bảo trì.
6. Chạy `python -m app.bootstrap`. Development tự lặp bước này lúc ứng dụng khởi động. Production dùng mật khẩu mạnh nhập qua terminal hoặc biến `ADMIN_INITIAL_PASSWORD` dùng một lần. Lệnh giữ mật khẩu hiện tại nếu tài khoản đã tồn tại. Để khôi phục tài khoản qua kênh quản trị riêng, chạy `python -m app.bootstrap --rotate-admin`, lệnh thu hồi tất cả phiên và ghi audit trong cùng giao dịch.

Ứng dụng dùng connection pool ở chế độ session. Giới hạn tối đa 5 kết nối mỗi tiến trình, timeout truy vấn 8 giây. Chạy `python -m app.maintenance` hằng ngày bằng kết nối bảo trì riêng để dọn phiên hết hạn, bộ đếm đăng nhập cũ và audit quá 180 ngày. Sao lưu theo chính sách vận hành của dự án.
