# Kiến trúc

FastAPI và Jinja2 phục vụ HTML phía máy chủ. Các biểu mẫu dùng POST cùng origin và chuyển hướng sau khi thay đổi thành công. JavaScript bổ sung trải nghiệm hiển thị, đồng hồ, menu thu gọn và hộp thoại chi tiết. Mỗi bản ghi có URL riêng để mở trực tiếp.

- Presentation trong `app/presentation` xử lý yêu cầu, quyền, trạng thái HTTP và template.
- Application trong `app/application` quản lý phiên, tài khoản, audit, tổng quan và danh mục quyền.
- Data access trong `app/data_access` quản lý kết nối, tham số truy vấn và giao dịch PostgreSQL. Model tài khoản nằm trong `app/domain`.

Khi thêm phân hệ, khai báo mục menu và quyền trong registry, thêm permission bằng migration, đặt router dưới presentation và kiểm tra quyền bằng `require()`. Dùng các lớp CSS và thành phần bảng, form, trạng thái và hộp thoại sẵn có. Trả lỗi bằng mã HTTP phù hợp và bao gồm mã yêu cầu. Với thao tác cần audit nguyên tử, gọi `AuditLogService.record(..., db=db)` trong giao dịch nghiệp vụ.

Giao diện kế thừa từ WEB_BRCD tại commit `ec823881a5ed6c5cdd10459c34247f478a5a3bd7`. Chủ dự án xác nhận quyền tái sử dụng logo, giao diện và mã giao diện. Đăng nhập giữ ảnh và bố cục nguồn. Khung quản trị giữ sidebar, biểu tượng liên quan, bố cục và CSS. Dashboard và các màn hình dữ liệu chỉ hiển thị nội dung thuộc giai đoạn đầu. Repository Supabase của mẫu gắn với các bảng và phân hệ cũ nên hệ thống dùng repository PostgreSQL riêng.
