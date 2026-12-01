# Báo cáo kiểm thử

Ngày 01/12/2026 · Nhánh `codex/admin-foundation`

| Hạng mục | Kết quả |
| --- | --- |
| Pytest và Playwright | 9 bài đạt trên Windows, Python 3.12 và PostgreSQL 17.6 cục bộ. |
| Xác thực | Đạt khi đăng nhập đúng và sai, giới hạn số lượt thử, kiểm tra CSRF, hết hạn phiên, đổi mật khẩu và đăng xuất. Production từ chối mật khẩu khởi tạo và phát hành cookie Secure. |
| Tài khoản khởi tạo | Development tự tạo Admin trên database đầu tiên. Kiểm tra khởi động lại giữ ID và mật khẩu đã đổi. |
| Quyền và giao dịch | RLS chặn dữ liệu của role khách. Role runtime bị từ chối xóa audit. Route Admin trả 403 khi thiếu quyền. Cập nhật tài khoản rollback khi audit lỗi. |
| Nhật ký | Đạt kiểm tra tìm kiếm, tổ hợp bộ lọc, 25 dòng mỗi trang, CSV, trạng thái và hộp thoại chi tiết. |
| Giao diện | Chromium ở 320, 375, 390, 430, 768, 1024, 1280, 1440 và 1920px. WebKit ở 390 và 768px. Kiểm tra thêm 844×390, không tràn ngang toàn trang và không phát hiện lỗi JavaScript trong luồng Playwright. Ảnh local lưu ở `test-results/`. |
| Nhận diện | Đối chiếu byte các tệp logo, ảnh đăng nhập và CSS bằng bản gốc tại commit WEB_BRCD ghi trong tài liệu kiến trúc. Kiểm tra ảnh chụp trực quan trên các nhóm kích thước màn hình. |
| Cấu hình | Render Blueprint đạt kiểm tra JSON Schema chính thức. Workflow YAML đọc được, Python bytecode compile và kiểm tra cú pháp JS đạt. |
| Docker và GitHub Actions | Docker CLI chưa có trong môi trường cục bộ. Workflow GitHub Actions chạy lại bộ kiểm thử và build, rồi kiểm tra import ứng dụng trong image. [Xem kết quả CI của nhánh](https://github.com/BO-QUYEN/HETHONGDACBIET/actions?query=branch%3Acodex%2Fadmin-foundation). |
| Supabase và Render đích | Chưa kiểm tra kết nối hoặc deploy vì chưa có project và thông số môi trường đích. |

Pytest báo một cảnh báo deprecation từ Starlette TestClient về alias AnyIO. Cảnh báo này không gây lỗi kiểm thử.
