# Triển khai

## Development

Tạo cơ sở dữ liệu riêng, cấu hình theo [DATABASE.md](DATABASE.md), sao chép `.env.example` thành `.env` và điền các URL kết nối. Chạy:

```sh
python -m pip install -r requirements.txt
python -m uvicorn app.main:create_app --factory --no-access-log
```

Mở địa chỉ `BASE_URL`. Dùng `admin/admin` khi kiểm thử trên môi trường riêng.

## Render

Blueprint dùng Docker, endpoint `/health` kiểm tra truy cập dữ liệu và tắt triển khai tự động. CI chạy kiểm thử và Docker build trên branch/PR. Việc đưa bản đã duyệt lên môi trường đích thực hiện qua Render sau khi có chỉ thị triển khai.

1. Chuẩn bị Supabase production riêng và khởi tạo Admin bằng kết nối quản trị như [DATABASE.md](DATABASE.md).
2. Liên kết nhánh được duyệt với Render. Kiểm tra cấu hình Blueprint trước khi áp dụng.
3. Đặt `APP_ENV=production`, `BASE_URL` bằng origin HTTPS của dịch vụ và `DATABASE_URL` bằng kết nối runtime. Production yêu cầu `sslmode=verify-full`. Cấu hình trust root libpq phù hợp, dùng CA của Supabase khi cần. Hosting chỉ nhận DSN của role backend.
4. Chạy maintenance bằng job riêng và cấu hình nơi thu thập logs. Xác minh `/health`, thực hiện smoke test với tài khoản đã khởi tạo và kiểm tra nhật ký.
5. Khi có tên miền riêng, thêm custom domain trong Render, cấu hình DNS như Dashboard hướng dẫn, xác minh TLS, rồi cập nhật `BASE_URL`. Form đăng nhập dùng đường dẫn tương đối và cùng origin. Cập nhật proxy tin cậy nếu hạ tầng thay đổi.

Cấu hình cần điền gồm project Supabase, DSN quản trị và DSN runtime, CA xác minh TLS nếu cần, mật khẩu Admin production, origin HTTPS, địa chỉ proxy tin cậy nếu cần, và job bảo trì. Blueprint dùng gói miễn phí để chuẩn bị cấu hình.

Tham khảo [kết nối Supabase](https://supabase.com/docs/guides/database/connecting-to-postgres) và [Render Blueprint](https://render.com/docs/blueprint-spec).
## Trình duyệt từ xa eOffice

Áp dụng migration `20261207030242_remote_browser_permission.sql` ở môi trường cần bật tính năng. Đặt secret `BROWSERLESS_TOKEN` trong Render với tài khoản Browserless được phép xử lý phiên eOffice và hỗ trợ Live URL cùng reconnect. Mỗi lần mở tạo phiên trình duyệt riêng. Người dùng đăng nhập trực tiếp với VNPT trong phiên xem tối đa 90 giây.
## Max tool

Chuyển kho `BO-QUYEN/MAXTOOL` sang Private. Tạo fine-grained GitHub token chỉ cho kho này với quyền **Contents: Read and write** và đặt vào biến `MAXTOOL_GITHUB_TOKEN` trên Render. Áp dụng migration `20261211013452_maxtool_upload_permission.sql` để cấp quyền đăng tool cho `super_admin`. Mỗi tool được lưu dưới dạng release cùng tệp đính kèm trong MAXTOOL. Tệp tải về đi qua route đã xác thực của ứng dụng.
