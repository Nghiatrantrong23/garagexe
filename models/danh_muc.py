"""Các trường cho phép sửa; không nhận tên bảng/cột tùy ý từ giao diện."""

# Danh sách màu sắc tiêu chuẩn cho xe
MAU_SAC_OPTIONS = [
    "Trắng", "Đen", "Bạc", "Xám", "Đỏ", "Xanh dương", "Xanh lá",
    "Vàng", "Cam", "Nâu", "Hồng", "Tím", "Khác",
]

CATALOGS = {
    "khach_hang": {
        "title": "Khách hàng", "key": "ma_kh",
        "search_placeholder": "Tìm tên, số điện thoại, địa chỉ…",
        "search_cols": None,  # None = tìm toàn bộ
        "fields": [("ho_ten", "Họ tên", "text", True),
                   ("so_dien_thoai", "Số điện thoại", "phone", False),
                   ("dia_chi", "Địa chỉ", "text", False),
                   ("email", "Email", "email", False),
                   ("loai_khach", "Loại khách", "customer_type", True),
                   ("ma_so_thue", "Mã số thuế", "text", False),
                   ("ten_xuat_hoa_don", "Đơn vị xuất hóa đơn", "text", False)],
    },
    "xe": {
        "title": "Xe", "key": "bien_so",
        "search_placeholder": "Tìm biển số, chủ xe, hãng, dòng xe…",
        "search_cols": None,
        "fields": [("bien_so", "Biển số", "plate", True),
                   ("ma_kh", "Chủ xe", "khach_hang", True),
                   ("ma_hang_xe", "Hãng xe", "hang_xe", True),
                   ("doi_xe", "Dòng xe", "text", False),
                   ("nam_san_xuat", "Năm sản xuất", "year", False),
                   ("mau_sac", "Màu sắc", "color", False),
                   ("so_khung", "Số khung", "text", False),
                   ("so_may", "Số máy", "text", False),
                   ("han_dang_kiem", "Hạn đăng kiểm (dd/mm/yyyy)", "optional_date", False),
                   ("han_bao_hiem", "Hạn bảo hiểm (dd/mm/yyyy)", "optional_date", False)],
    },
    "hang_xe": {
        "title": "Hãng xe", "key": "ma_hang_xe",
        "search_placeholder": "Tìm tên hãng, xuất xứ…",
        "search_cols": None,
        "fields": [("ten_hang_xe", "Tên hãng", "text", True),
                   ("xuat_xu", "Xuất xứ", "text", False),
                   ("dang_hoat_dong", "Đang hoạt động", "bool", False)],
    },
    "dich_vu": {
        "title": "Dịch vụ", "key": "ma_dich_vu",
        "search_placeholder": "Tìm tên dịch vụ…",
        "search_cols": None,
        "fields": [("ten_dich_vu", "Tên dịch vụ", "text", True),
                   ("don_gia_cong_hien_tai", "Đơn giá công (đ)", "money", True),
                   ("thoi_gian_dinh_muc_gio", "Định mức (giờ)", "hours", False),
                   ("dang_hoat_dong", "Đang hoạt động", "bool", False)],
    },
    "phu_tung": {
        "title": "Phụ tùng", "key": "ma_phu_tung",
        "search_placeholder": "Tìm tên phụ tùng, đơn vị tính…",
        "search_cols": None,
        "fields": [("ten_phu_tung", "Tên phụ tùng", "text", True),
                   ("don_vi_tinh", "Đơn vị tính", "part_unit", True),
                   ("muc_ton_toi_thieu", "Tồn tối thiểu", "int", True),
                   ("don_gia_ban_hien_tai", "Giá bán (đ)", "money", True),
                   ("dang_hoat_dong", "Đang hoạt động", "bool", False)],
        "extra": [("so_luong_ton", "Tồn kho"),
                  ("don_gia_nhap_gan_nhat", "Giá nhập gần nhất"),
                  ("gia_von_binh_quan", "Giá vốn bình quân"),
                  ("moc_gia_von_luc", "Mốc giá vốn")],
    },
    "nha_cung_cap": {
        "title": "Nhà cung cấp", "key": "ma_ncc",
        "search_placeholder": "Tìm tên nhà cung cấp, số điện thoại…",
        "search_cols": None,
        "fields": [("ten_ncc", "Tên nhà cung cấp", "text", True),
                   ("so_dien_thoai", "Số điện thoại", "phone", True),
                   ("nguoi_lien_he", "Người liên hệ", "text", False),
                   ("ma_so_thue", "Mã số thuế", "text", False),
                   ("dia_chi", "Địa chỉ", "text", False),
                   ("dieu_khoan_thanh_toan", "Điều khoản thanh toán", "text", False),
                   ("dang_hoat_dong", "Đang hoạt động", "bool", False)],
    },
}

PART_UNITS = ("cái", "bộ", "chiếc", "cặp", "lít", "chai", "hộp", "tuýp", "kg", "g", "m", "cuộn", "can", "túi")

PRIORITIES = {0: "Bình thường", 1: "Ưu tiên", 2: "Khẩn"}

STATUS_LABELS = {
    "cho_xac_nhan": "Chờ xác nhận", "da_xac_nhan": "Đã xác nhận",
    "da_tiep_nhan": "Đã tiếp nhận", "da_huy": "Đã hủy lịch",
    "CHO_BAO_GIA": "Chờ kiểm tra / báo giá",
    "CHO_DUYET_BAO_GIA": "Chờ khách duyệt báo giá",
    "DA_DUYET_BAO_GIA": "Đã duyệt báo giá",
    "DANG_SUA_CHUA": "Đang sửa chữa", "CHO_PHU_TUNG": "Chờ phụ tùng",
    "CHO_DUYET_BO_SUNG": "Chờ duyệt bổ sung",
    "HOAN_THANH_KY_THUAT": "Hoàn thành kỹ thuật",
    "DUNG_SUA_CHUA": "Đã dừng sửa chữa",
    "CHO_BAN_GIAO": "Chờ bàn giao xe",
    "DA_GIAO_CON_NO": "Đã giao, còn nợ", "DA_DONG": "Đã thanh toán & bàn giao",
    "DA_HUY": "Đã hủy", "KHACH_TU_CHOI": "Khách từ chối báo giá",
    "CHO_THUC_HIEN": "Chờ thực hiện",
    "DANG_THUC_HIEN": "Đang thực hiện", "HOAN_THANH": "Hoàn thành",
    "CHUA_THANH_TOAN": "Chưa thanh toán",
    "THANH_TOAN_MOT_PHAN": "Thanh toán một phần",
    "DA_THANH_TOAN": "Đã thanh toán", "CHU_GARAGE": "Chủ garage",
    "TIEP_NHAN": "Tiếp nhận", "KY_THUAT_VIEN": "Kỹ thuật viên",
    "NHAN_VIEN_KHO": "Nhân viên kho", "BAO_GIA": "Báo giá",
    "BO_SUNG": "Bổ sung", "TIEN_MAT": "Tiền mặt",
    "CHUYEN_KHOAN": "Chuyển khoản", "THE": "Thẻ",
    "NHAP": "Nhập", "XUAT": "Xuất", "HOAN_TRA": "Hoàn trả", "KIEM_KE": "Kiểm kê", "HUY_NHAP": "Hủy nhập",
}
