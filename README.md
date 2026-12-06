# Quản lý Garage Xe (PyQt5 + PostgreSQL)

## Cài đặt
```
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt

createdb garage
psql -d garage -f db/schema.sql
psql -d garage -f db/seed.sql
python -m db.migrate
```

## Cấu hình kết nối (biến môi trường, có mặc định trong config.py)
GARAGE_DB_HOST, GARAGE_DB_PORT, GARAGE_DB_NAME, GARAGE_DB_USER, GARAGE_DB_PASSWORD

Sao chép `.env.example` thành `.env`, nhập thông tin PostgreSQL local.
Ứng dụng tự đọc `.env` cạnh `config.py`; biến môi trường được ưu tiên.
`.env` và `runtime.local.json` được bỏ qua khi quản lý mã nguồn.

## Chạy
```
python main.py
```
Tài khoản mẫu (mật khẩu 123456): chu, tiepnhan, ktv1, ktv2, kho

Trên Windows có thể nhấp đúp `Chay_Garage.cmd`. Launcher dùng `.venv` trong dự án,
hoặc đường dẫn Python ở `runtime.local.json` nếu máy đã cấu hình môi trường riêng.
Tệp runtime local có dạng `{"python": "C:\\path\\to\\venv\\Scripts\\pythonw.exe"}`.

### Nâng cấp database đã có dữ liệu

Sao lưu database rồi chạy `python -m db.migrate` bằng Python của ứng dụng. Launcher
cũng áp dụng migration khi khởi động. Mỗi migration được ghi trong `garage_migration`,
các lệnh chưa áp dụng chạy trong cùng một giao dịch. Database cũ dùng
`db/schema.sql` làm mốc gốc. Phiếu đã đóng trước bản nâng cấp được đánh dấu là
hồ sơ cũ. Phiếu ở trạng thái đã giao còn nợ từ bản cũ có thể thu nốt trên hóa đơn
sẵn có. Kiểm tra số khung trùng báo VIN và biển số liên quan để đối chiếu hồ sơ.

## Chức năng đã triển khai

- Khách hàng, xe, hãng xe: thêm, sửa, tìm theo tên / điện thoại / biển số.
- Lịch hẹn sửa chữa: lọc theo ngày/trạng thái, phân công kỹ thuật viên, chống trùng khung giờ và giới hạn công suất tiếp nhận; chuyển lịch đã xác nhận thành phiếu tiếp nhận.
- Tiếp nhận: lưu ODO, tình trạng xe, tạo đồng thời phiếu sửa chữa;
  chặn xe đang có phiếu mở và ODO nhỏ hơn lần trước.
- Chẩn đoán, báo giá dịch vụ / phụ tùng, chỉnh lại trước duyệt,
  ghi nhận khách đồng ý, hủy kèm lý do, duyệt hoặc từ chối bổ sung.
  Giá được giữ tại thời điểm lập hạng mục.
- Phân công kỹ thuật viên, bắt đầu / hoàn thành từng việc, chờ phụ tùng,
  nghiệm thu theo checklist hoặc dừng sửa và chốt công, vật tư.
- Danh mục phụ tùng / nhà cung cấp, nhập kho nhiều dòng, xuất theo báo giá đã
  duyệt, hoàn trả phần thừa, kiểm kê và tra biến động kho.
- Hóa đơn theo công được tính và phụ tùng thực dùng sau hoàn trả, VAT mặc định,
  duyệt giảm giá vượt ngưỡng, thu từng đợt và công nợ theo khách.
- Xem trước / in phiếu tiếp nhận, báo giá và hóa đơn bằng hộp thoại in của Qt.
- Nhân viên, vai trò, khóa tài khoản, đổi mật khẩu cá nhân, thu hồi phiên đã bị khóa / đổi quyền.
- Báo cáo hóa đơn, thực thu, tiền công theo dịch vụ và kỹ thuật viên, công nợ,
  cảnh báo tồn thấp và danh sách xe quá hẹn giao.
- Tra cứu toàn bộ lịch sử phiếu và người chuyển trạng thái; đăng xuất / đăng nhập lại.

## Chạy thử một quy trình

1. Đăng nhập `chu` để thao tác toàn bộ, hoặc đăng nhập theo vai trò tương ứng.
2. Trong **Khách hàng & xe**, tạo khách và đăng ký xe.
3. Trong **Sửa chữa & xuất kho**, chọn **Tiếp nhận xe**, nhập ODO và tình trạng.
4. Mở phiếu, ghi chẩn đoán; thêm dịch vụ và phụ tùng, gửi báo giá rồi ghi nhận khách đồng ý.
5. Phân công kỹ thuật viên. Nhân viên `kho` nhập kho nếu thiếu và xuất phụ tùng từ tab báo giá.
6. Kỹ thuật viên được giao bắt đầu và hoàn thành từng việc. Hoàn trả phụ tùng
   thừa trước khi lập hóa đơn. Người nghiệm thu xác nhận đủ 4 mục, ghi chú nếu
   cần. Người nghiệm thu phải khác kỹ thuật viên đã sửa trên phiếu.
7. Khi nghiệm thu đạt hoặc chốt dừng sửa, Garage tạo hóa đơn nháp. Tiếp nhận
   kiểm tra giảm giá, VAT và chốt hóa đơn trên phiếu trước khi thu tiền. Bản nháp
   chỉ xuất hiện trên phiếu. Trong **Hóa đơn & công nợ** có thể xem hạng
   mục, hẹn trả, thu tiền và in. Sau khi thu đủ, phiếu ở **Chờ bàn giao xe**.
8. Bấm **Giao xe**, điền người nhận và ODO ra. Khi đã giao và đã thu đủ, phiếu
   sửa chữa đóng. Nếu cần giao khi còn nợ, chủ garage **Duyệt giao còn nợ**
   kèm lý do, rồi tiếp nhận xác nhận **Giao xe**. Thu tiếp trên hóa đơn cũ.

### Các luồng mới

| Mã | Vị trí và cách sử dụng |
|---|---|
| CT01 | **Giao xe** ở phiếu hoặc hóa đơn. Tab **Nghiệm thu & bàn giao** lưu người giao, người nhận, ODO ra, thời điểm và phê duyệt giao còn nợ. |
| CT02 | Chủ garage bấm **Dừng sửa và chốt phí** trên phiếu đã bắt đầu. Nhập tiền công từng dòng từ 0 đến mức đã duyệt và số vật tư chưa dùng đủ điều kiện trả lại. Xác nhận đối chiếu, lưu, rồi lập hóa đơn cho phần đã chốt. |
| CT03 | **Nghiệm thu kỹ thuật** lưu checklist, người nghiệm thu độc lập, thời điểm, ghi chú và bằng chứng ảnh/video nếu có. |
| CT04 | Chủ garage mở **Tổng quan & báo cáo → Cấu hình VAT & giảm giá**. Mặc định lúc nâng cấp là VAT 0% và ngưỡng giảm 100% để chủ garage đặt chính sách. Vượt tỷ lệ tính trên tiền hàng, tiếp nhận gửi **Đề nghị giảm giá**. Chủ garage xem và **Duyệt giảm giá** trên phiếu. Hóa đơn lưu thuế suất và liên kết mức duyệt đúng với tiền hàng, giảm giá và VAT. |
| CT05 | **Hóa đơn & công nợ → Hẹn trả nợ** để đặt hoặc bỏ hẹn trả. **Công nợ theo khách** nhóm số dư và mở danh sách khoản nợ từng khách. Tuổi nợ tính theo số ngày lịch từ ngày lập hóa đơn. Quá hạn khi qua ngày hẹn và còn số dư. |
| CT06 | **Kho & nhà cung cấp → Nhập kho → Nhập phụ tùng**. Chọn một nhà cung cấp, thêm/sửa/bỏ nhiều dòng rồi lưu một lần. Các phiếu cũ xuất hiện trong cùng bảng tra cứu. |
| CT07 | Chủ garage chọn phụ tùng → **Kiểm kê / điều chỉnh**. Nhập tồn thực tế, lý do và xác nhận giá vốn nếu có chứng từ. Tab **Kiểm kê** và **Biến động kho** lưu người, số trước/sau, chênh lệch, thời điểm và mã tham chiếu. |
| CT08 | **Tổng quan & báo cáo** có tiền công theo dịch vụ, tiền công theo kỹ thuật viên và hẹn giao quá hạn. Tiền công tính trên hóa đơn trong kỳ trước giảm giá/VAT. Mỗi dòng công tính một lần cho kỹ thuật viên được phân công. Dòng thiếu người được xếp vào nhóm **Chưa phân công**. |
| CT09 | Mở phiếu và bấm **Hẹn giao xe** để đặt hoặc bỏ thời điểm hẹn, chọn Bình thường/Ưu tiên/Khẩn. Danh sách sửa chữa lọc được **Chỉ quá hạn**. Nhãn áp dụng khi đã qua hẹn và xe vẫn ở xưởng, trừ phiếu đã hủy. |
| CT10 | Hạng mục mở rộng. `garage_usecase_diagrams.puml` ghi rõ loại quản lý lịch hẹn ra khỏi đề cương. Nhắc bảo dưỡng cần lịch sử mốc bảo dưỡng và ODO cập nhật. Bảo hành cần quy tắc hạng mục, điều kiện và thời hạn. Hẹn giao xe của CT09 là trường trên phiếu đang xử lý. |
| CT11 | **Đổi mật khẩu** ở menu tài khoản. Xác minh mật khẩu hiện tại và xác nhận hai lần mật khẩu mới. Sau khi lưu, đăng nhập lại bằng mật khẩu mới. |
| CT12 | **Khách hàng & xe → Xe**. VIN được viết hoa, bỏ khoảng trắng và dấu gạch nối. Có thể để trống. Chỉ mục duy nhất so theo VIN chuẩn hóa. |

Giá vốn bình quân bắt đầu khi nhập vào tồn bằng 0 hoặc khi chủ garage xác nhận
giá vốn của lượng tồn thực tế có chứng từ. Các lần nhập sau tính bình quân theo
số lượng. Xuất kho lưu giá vốn tại lúc xuất. Khi hoàn trả, lượng trả mang giá
vốn của lần xuất, và giá vốn bình quân trở về chưa xác định nếu lô hoàn thiếu
giá vốn. Tồn trước nâng cấp chưa xác minh hiển thị giá vốn bình quân trống.
Báo cáo mới dùng tiền công đã lập hóa đơn. Lợi nhuận gộp và thời gian thực tế
cần dữ liệu giá vốn đầy đủ và mốc bắt đầu/kết thúc theo hạng mục.

## Đối chiếu Chương 2 với ứng dụng

- Giờ ghi sổ là `Asia/Ho_Chi_Minh`. Giờ hẹn nằm ở `phieu_sua_chua.hen_giao_luc`. `giao_xe` ghi bàn giao thực tế; `v_hen_giao` xác định quá hạn. Không có bảng `lich_hen`.
- `chi_tiet_bao_gia_phu_tung` lưu dự kiến; `chi_tiet_phu_tung_su_dung` lưu xuất thực tế. `hoan_tra_phu_tung` ghi trả kho. Vai trò lấy theo `nhan_vien → tai_khoan → vai_tro`.
- `nghiem_thu` lưu 4 kiểm tra bắt buộc, 4 mục tùy trường hợp và 2 mục bảo dưỡng định kỳ; `phien_ban_bao_gia` lưu phiên bản báo giá; `dung_sua_chua` lưu kết quả dừng và chốt phí.
- Khách có email, loại khách và thông tin xuất hóa đơn. Xe có năm sản xuất, VIN, số máy, hạn đăng kiểm/bảo hiểm. Phiếu tiếp nhận lưu khách tại thời điểm nhận, nhiên liệu, ngoại thất, tài sản, chữ ký và ảnh ở `anh_bien_ban_tiep_nhan`.
- UC18 có các báo cáo theo ngày, thu tiền và VAT, công nợ, nhập–xuất–tồn, xe trong xưởng, chỉ số quản trị, tiền công, giờ làm, tồn thấp, trễ hẹn, xe tiếp nhận và lợi nhuận.
- Mã trạng thái phiếu theo `models/trang_thai.py`: `CHO_BAO_GIA`, `CHO_DUYET_BAO_GIA`, `DA_DUYET_BAO_GIA`, `DANG_SUA_CHUA`, `CHO_PHU_TUNG`, `CHO_DUYET_BO_SUNG`, `HOAN_THANH_KY_THUAT`, `DUNG_SUA_CHUA`, `CHO_BAN_GIAO`, `DA_GIAO_CON_NO`, `DA_DONG`, `DA_HUY`, `KHACH_TU_CHOI`.
- ODO tiếp nhận mặc định cảnh báo trên 400.000 km và chặn trên 1.000.000 km. Có thể cấu hình bằng `GARAGE_ODO_WARNING_KM` và `GARAGE_ODO_MAX_KM`.

## Test
```
pytest -v
```

Kết quả benchmark được cập nhật tại `tests/performance_results.csv`. Giới hạn số xe mỗi khung giờ lịch hẹn mặc định là 3 và có thể cấu hình bằng `GARAGE_BOOKING_SLOT_CAPACITY`.

Các test tự tạo schema `garage_test_<uuid>` trong database đã cấu hình, nạp
schema / seed riêng và xóa schema test khi kết thúc. Tài khoản PostgreSQL chạy test
cần quyền tạo schema. Test không chỉnh sửa các bảng trong schema `public`.
Kiểm thử gồm luồng nghiệp vụ, phân quyền, thu tiền / xuất kho đồng thời và giao diện Qt offscreen.

## Quy ước
- Form (views) chỉ gọi Controller; Controller chỉ gọi DAO; DAO chỉ chạm CSDL.
- Tên method đổi camelCase trong sơ đồ sang snake_case: dangNhap -> dang_nhap.
- Lỗi nghiệp vụ: Controller ném LoiNghiepVu, Form bắt và hiển thị.
- Trạng thái dùng enum trong models/trang_thai.py, không gõ chuỗi.
