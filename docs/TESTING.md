# Kiểm thử

Cài `requirements-test.txt`. Chuẩn bị PostgreSQL 17 chạy local với cơ sở dữ liệu rỗng `admin_foundation_test` trên cluster dành riêng cho kiểm thử. Đặt `TEST_DATABASE_URL` trỏ tới cơ sở dữ liệu này bằng role quản trị có quyền tạo role. Suite tự áp dụng migration, tạo role runtime giới hạn và dọn các đối tượng nó tạo. Sau đó chạy:

```sh
python -m playwright install chromium webkit
python -m pytest -q
```

CI cài thêm các thư viện hệ điều hành cho trình duyệt bằng `playwright install --with-deps`. Kết quả ảnh nằm trong `test-results/` và được đính kèm vào workflow run.

Xem [báo cáo kiểm thử](TEST-REPORT.md) cho kết quả bàn giao.

## Hạng mục

- Pytest với PostgreSQL thực cho login đúng/sai, rate limit, logout, CSRF, hết hạn và thu hồi phiên, RBAC, RLS, thay đổi tài khoản và rollback khi audit lỗi.
- Kiểm tra tìm kiếm, lọc, phân trang, CSV, giới hạn dữ liệu, giờ Việt Nam và xử lý nội dung CSV.
- Playwright Chromium ở 320, 375, 390, 430, 768, 1024, 1280, 1440 và 1920px. WebKit ở 390 và 768px. Thêm kiểm tra màn hình ngang 844×390. Luồng gồm Enter, toggle mật khẩu, điều hướng, chiều rộng trang, hộp thoại và lỗi JavaScript.
- Hạ tầng đích cần chạy smoke test sau khi có cấu hình Supabase và Render.
