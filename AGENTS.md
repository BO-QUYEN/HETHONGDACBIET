# HỆ THỐNG QUẢN TRỊ ĐẶC BIỆT

- Đọc README và docs/ARCHITECTURE.md trước khi mở rộng.
- Giữ luồng controller → service → repository → PostgreSQL. Template chỉ định dạng và hiển thị.
- Khai báo mục điều hướng tập trung tại app/application/permissions.py. Mỗi route riêng tư phải có dependency kiểm quyền. Bổ sung quyền mới bằng migration.
- Dùng AuditLogService cho sự kiện. Thao tác quan trọng và audit chạy cùng giao dịch. Các sự kiện dùng nội dung định sẵn, tránh thu thập thông tin xác thực và payload.
- Dùng thành phần, màu sắc, logo và layout đã kế thừa khi thêm màn hình. Giữ CSS bổ sung trong foundation.css hoặc tệp riêng theo module.
- Mọi sửa đổi schema đi qua migration. Cơ sở dữ liệu runtime dùng role giới hạn. CI chạy pytest và Playwright với PostgreSQL riêng.
- Làm việc trên branch phát triển. Việc merge, deploy production và thay đổi dữ liệu production cần chỉ thị riêng của chủ dự án.
