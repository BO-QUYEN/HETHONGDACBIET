# HỆ THỐNG QUẢN TRỊ ĐẶC BIỆT

Nền tảng quản trị dùng FastAPI, Jinja2 và Supabase PostgreSQL. Giai đoạn đầu gồm đăng nhập, đăng xuất, Tổng quan, Nhật ký sử dụng và Cấu hình tài khoản Admin.

1. Cài Python 3.12 và `python -m pip install -r requirements.txt`.
2. Thiết lập database theo [Cơ sở dữ liệu](docs/DATABASE.md) và điền các biến trong `.env.example` vào `.env`.
3. Chạy `python -m uvicorn app.main:create_app --factory --no-access-log` và mở origin đã cấu hình. Trong development riêng, tài khoản khởi tạo là `admin/admin`.

| Tài liệu | Nội dung |
| --- | --- |
| [Kiến trúc](docs/ARCHITECTURE.md) | Các lớp MVC, điều hướng, quyền và mở rộng phân hệ |
| [Cơ sở dữ liệu](docs/DATABASE.md) | Migration, role runtime và tài khoản Admin |
| [Bảo mật](docs/SECURITY.md) | Phiên, audit và quyền truy cập |
| [Triển khai](docs/DEPLOYMENT.md) | Docker, Render, biến môi trường và tên miền |
| [Kiểm thử](docs/TESTING.md) | Pytest, Playwright và CI |
