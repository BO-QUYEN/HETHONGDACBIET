# Nâng cấp Quản trị hệ thống

## Triển khai và phục hồi

1. Sao lưu PostgreSQL và diễn tập trên bản sao staging bằng cùng role runtime.
2. Chạy migration `20261216020744_system_catalog.sql` trong một giao dịch bằng role quản trị. Migration gieo danh mục từ các route hiện có và ánh xạ những quyền truy cập đã lưu.
3. Triển khai mã mới sau khi migration thành công. Kiểm tra đăng nhập, menu, quyền truy cập trực tiếp và nhật ký bằng một Super Admin cùng một tài khoản thường.
4. Nếu cần quay lui ứng dụng, triển khai lại image trước nâng cấp. Giữ bảng và cột mới để bảo toàn bản ghi phát sinh. Trước khi mở lại cho người dùng thường, kiểm tra chênh lệch quyền vì phiên bản cũ đọc `role_permissions` thay vì `role_menus`. Khôi phục bản sao lưu chỉ sau khi đã đánh giá và lưu riêng dữ liệu mới.

## Đường dẫn quản trị

| Đường dẫn | Phương thức | Chức năng |
| --- | --- | --- |
| `/account/manage` | GET, POST | Danh sách và quản lý tài khoản |
| `/system/catalog` | GET, POST | Xem cây và tạo chức năng |
| `/system/catalog/{node_id}` | POST | Sửa hoặc xóa mục |
| `/system/catalog/move/node` | POST | Di chuyển mục |
| `/system/roles` | GET, POST | Danh sách, tạo, sao chép, sửa và xóa nhóm |
| `/system/assignments` | GET, POST | Gán, thu hồi hoặc thay thế nhóm thường |
| `/system/logs`, `/system/logs/{event_id}` | GET | Tra cứu nhật ký |
| `/pages/{slug}` | GET | Trang động theo danh mục |
| `/session/home`, `/session/menu-revision` | GET | Điều hướng an toàn và kiểm tra thay đổi quyền |

Các quyền được hợp theo ID danh mục qua nhóm đang hoạt động và đọc lại trên mỗi yêu cầu. Các thao tác quản trị cốt lõi yêu cầu Super Admin. Migration giữ quyền Max tool của các tài khoản đã tồn tại qua nhóm `legacy_maxtool`. Tài khoản tạo mới cần được gán nhóm có quyền truy cập. Các quyền thao tác kế thừa vẫn được giữ để tránh mở rộng quyền của tài khoản đã tồn tại.
