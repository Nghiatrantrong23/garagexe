# Đối chiếu Tổng quan & báo cáo và Khách hàng & xe

Các đường dẫn trong bảng tính từ thư mục `garage`. Cột **Cách kiểm tra và kết quả mong đợi** là kịch bản nghiệm thu. Các ca tự động nằm trong `tests/test_customer_reporting.py`, `tests/test_dashboard.py`, `tests/test_views.py`, `tests/test_garage.py` và `tests/test_upgrades.py`.

## P0

| Mã | Đối chiếu | Tệp | Cách kiểm tra và kết quả mong đợi |
|---|---|---|---|
| A1 | Xác nhận. Database dùng Los Angeles; giờ ghi sổ là `timestamp without time zone`. | `db/schema.sql`, `db/connection.py`, `db/migrations/008_vietnam_clock.sql` | Kiểm tra kỳ quanh 23:30/00:30. Dữ liệu nằm đúng ngày Việt Nam, lịch cũ chuyển theo offset của từng ngày. |
| A2 | Xác nhận font tăng độ đậm riêng ở trạng thái chọn. | `views/style.py` | Chọn các tab dài và Hôm nay. Chữ giữ cùng độ rộng khi đổi trạng thái. |
| A3 | Xác nhận. Báo cáo từng thiếu trạng thái kết thúc `KHACH_TU_CHOI` trong bộ lọc. | `dao/bao_cao.py`, `models/trang_thai.py`, `views/repair_pages.py` | Tạo hoặc tra phiếu từ chối. Số xe đang xử lý khớp danh sách sau khi bỏ các phiếu kết thúc. |
| A4 | Xác nhận view cũ làm tròn từng việc. Có việc thực tế rất ngắn. | `db/migrations/010_report_cost.sql`, `dao/bao_cao.py`, `views/report_widgets.py` | Ghi giờ nhiều việc có chờ kho. Báo cáo cộng số giờ trước khi hiển thị 2 chữ số; rê chuột để xem số giây. |
| A5 | Xác nhận thiếu ước tính công. Không xác nhận lỗi giá vốn cho hóa đơn không dùng phụ tùng vì view đã trả 0. | `db/migrations/010_report_cost.sql`, `dao/bao_cao.py`, `views/report_page.py` | Đặt đơn giá giờ, lập hóa đơn có công định mức. Xem nhãn Tạm tính rồi ghi chi phí thật. Thiếu chứng từ giá vốn hoặc thiếu định mức vẫn được báo rõ. |
| A6, B2 | Xác nhận số ODO bất thường và mặc định nhiên liệu. | `config.py`, `controllers/ctrl_garage.py`, `views/repair_pages.py` | Nhập 0, âm, thấp hơn lịch sử hoặc 10 triệu. Hệ thống chặn; 500.000 km cần xác nhận. Bỏ nhiên liệu, nhập `abcde` hoặc `aaaaa` thì không lưu. |
| B1 | Xác nhận bảng danh mục loại trường khóa `bien_so` khi dựng cột. | `views/catalog_pages.py`, `dao/dao_garage.py` | Mở tab Xe. Biển số ở cột đầu, SĐT riêng và Chủ xe rộng hơn Số máy. |
| B3 | Xác nhận thiếu đổi biển số và so sánh bỏ dấu phân cách. | `db/migrations/009_vehicle_registration.sql`, `dao/dao_garage.py`, `views/catalog_pages.py` | Thử 3 cách ghi cùng biển số, rồi Đổi biển số. Biến thể được nhận ra, phiếu cũ vẫn mở và có bản ghi biển trước/sau. |

## P1

| Mã | Đối chiếu | Tệp | Cách kiểm tra và kết quả mong đợi |
|---|---|---|---|
| A7 | Không xác nhận sai mặc định trong mã. | `views/report_page.py` | Mở phiên mới. Kỳ từ đầu tháng đến hôm nay; ngày đầu tháng trùng Hôm nay. |
| A8 | Không xác nhận 0/0 hiện giảm 100% trong mã hiện tại. Đã cập nhật theo yêu cầu. | `views/report_page.py`, `dao/bao_cao.py` | Chọn kỳ rỗng và đổi Cùng kỳ tháng trước. Mẫu số 0 hiện `—`; kỳ so sánh dịch một tháng. |
| A9 | Điều kiện chưa bàn giao đã có. Xác nhận thiếu lý do ở bảng trễ hẹn. | `dao/bao_cao.py`, `views/report_page.py` | Phiếu quá hạn sau nghiệm thu có lý do chưa lập/chốt hóa đơn, chờ thu tiền hoặc chờ giao. Phiếu đã giao rời hàng chờ. |
| A10 | Xác nhận bảng thiếu chi tiết và cảnh báo chỉ nêu một biển. | `db/migrations/012_intake_records.sql`, `dao/bao_cao.py`, `views/report_page.py` | Tạo 2 phiếu trễ. Dải hiện cả hai biển; bảng có hẹn gốc, hẹn sau bù, thời lượng, SĐT, KTV, ưu tiên. Hẹn gốc cũ thiếu căn cứ để trống. |
| A11 | Xác nhận thiếu người và giờ xuất. | `views/report_page.py` | Lọc một tab rồi xuất Excel/PDF/In. Đầu báo cáo ghi tên tab, kỳ, bộ lọc áp dụng, người và giờ xuất. |
| A12 | Quyền chủ garage đã có. Xác nhận thiếu lịch sử đầy đủ và giờ cập nhật trên trang. | `db/migrations/011_customer_records.sql`, `dao/dao_garage.py`, `views/report_page.py` | Đổi VAT rồi tải lại. Hóa đơn đã chốt giữ VAT cũ; có nhật ký người/giờ sửa. |
| B4–B5 | Xác nhận nút nhận xe chưa kiểm tra phiếu mở và thiếu cảnh báo nợ ở form tiếp nhận. | `dao/dao_garage.py`, `views/catalog_pages.py`, `views/repair_pages.py` | Chọn xe đang mở phiếu, nút bị khóa. Chọn xe của người còn nợ, form hiện số nợ. |
| B6–B7 | Xác nhận VIN cũ không đồng nhất. Danh sách gợi ý dòng và màu đã có. | `controllers/ctrl_garage.py`, `views/widgets.py` | VIN mới 17 ký tự và không I/O/Q; chọn hãng để gợi ý dòng. Nhập `DO` được chuẩn hóa thành `Đỏ`. |
| B8–B9 | Xác nhận tên thẻ dễ hiểu nhầm, thiếu nguồn cho ba cột xe và SĐT là bắt buộc. | `db/migrations/011_customer_records.sql`, `views/customer_detail_dialog.py` | Xem tổng giá trị hóa đơn, ODO và các hạn đã nhập. Tạo khách không SĐT và thêm nhiều người liên hệ. |

## P2 và tính năng mới

| Mã | Đối chiếu | Tệp | Cách kiểm tra và kết quả mong đợi |
|---|---|---|---|
| A13–A18 | Xác nhận cần điều chỉnh bố cục, thuật ngữ, chỉ báo thao tác và mốc ngày. Tên KTV đã lấy từ `nhan_vien.ho_ten`. | `views/report_widgets.py`, `views/report_page.py`, `views/main_window.py`, `models/danh_muc.py` | Kiểm tra bảng ngắn giãn theo chiều ngang, nhãn trạng thái có màu, thẻ có mũi tên và mỗi bảng ghi mốc ngày tương ứng. |
| A19–A21 | Bổ sung báo cáo. | `dao/bao_cao.py`, `views/report_page.py` | Mở hóa đơn từ Công nợ và xem nhóm tuổi nợ. Đối chiếu tồn đầu/cuối và biến động; xem tiền mặt/chuyển khoản/thẻ, VAT/giảm giá và ghi chênh lệch kiểm đếm. |
| A22–A23 | Bổ sung nhóm và chỉ số. | `dao/bao_cao.py`, `views/report_page.py` | Dùng bộ lọc Xe trong xưởng; chuyển giữa các bảng Hiệu suất & tiền công. Xem tỷ lệ từ chối, giờ phản hồi và giờ xe nằm xưởng. |
| B10–B11 | Có thao tác gộp theo xác nhận của chủ garage. Các hồ sơ nghi trùng giữ nguyên cho tới khi chọn gộp. | `dao/dao_garage.py`, `controllers/ctrl_garage.py`, `views/catalog_pages.py` | Chọn hồ sơ giữ lại và lý do. Lịch sử, xe và liên hệ chuyển sang hồ sơ giữ lại. Lễ tân không xuất Excel chứa dữ liệu khách/xe. |
| B12–B13 | Giao diện tiếp nhận được chia bước và chỉnh văn bản; tiền căn phải, đổi tên mốc lần vào xưởng. | `views/catalog_pages.py`, `views/repair_pages.py` | Mở máy 1366×768, xem form và thử cuộn phần nội dung. Nút lưu luôn có ở cuối; đọc được mô tả và mốc ODO. |
| B14–B15 | Bổ sung trường và biên bản. | `db/migrations/011_customer_records.sql`, `db/migrations/012_intake_records.sql`, `views/repair_pages.py` | Thêm ảnh, chữ ký, hư hỏng, tài sản, người mang xe và chìa khóa; chọn in sau khi lưu. |
| B16–B17 | Bổ sung lịch sử chủ xe, tìm nhanh, hai bước tiếp nhận, hạn xe và dịch vụ thay dầu. | `dao/dao_garage.py`, `views/catalog_pages.py`, `views/repair_pages.py` | Đổi chủ và xác nhận phiếu cũ thuộc khách cũ. Tìm xe theo SĐT; chọn Thay dầu để tạo dòng báo giá nháp và gợi ý giờ theo định mức khi có cấu hình. |

Các migration 008–012 có script tương ứng trong `db/rollback`. Hoàn tác về phiên bản ứng dụng cũ cần chạy theo thứ tự giảm dần. Sao lưu trước khi hoàn tác vì các bảng và cột bổ sung có thể đã có dữ liệu mới. Bản mô tả Chương 2 dạng Word chưa được cung cấp. Đối chiếu UC18 và mô hình dữ liệu nằm trong README và các tệp PlantUML của workspace.

## Kết quả kiểm tra

- 61 ca pytest đạt trên schema kiểm thử riêng. Tám ca hồi quy chạy lại sau các chỉnh sửa cuối cũng đạt.
- Đã biên dịch và kiểm tra cú pháp, thụt lề, khoảng trắng của 48 tệp Python.
- Đã áp dụng, hoàn tác rồi áp dụng lại migration 008–012 trên một bản sao PostgreSQL. Khi nâng cấp database đang dùng, số lượt tiếp nhận vẫn là 18. Đã mở báo cáo và chi tiết phiếu ở chế độ chỉ đọc sau chuyển đổi.
- Kiểm tra PyQt ở chế độ offscreen xác nhận các báo cáo mở được, bản xuất chọn đúng tab con và form tiếp nhận chuyển đủ hai bước trong kích thước giới hạn của màn 1366×768.
