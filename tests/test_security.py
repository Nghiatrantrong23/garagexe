"""Kiểm thử SQL injection và phân quyền tại biên Controller."""
import uuid

import pytest

from controllers.ctrl_xac_thuc import CtrlXacThuc
from db.connection import giao_dich
from errors import LoiNghiepVu


@pytest.mark.parametrize("payload", ["' OR '1'='1", "'; DROP TABLE tai_khoan; --"])
def test_login_sql_injection_is_treated_as_data(payload):
    with pytest.raises(LoiNghiepVu, match="Sai tên đăng nhập hoặc mật khẩu"):
        CtrlXacThuc().dang_nhap(payload, payload)
    with giao_dich() as cur:
        cur.execute("SELECT COUNT(*) AS total FROM tai_khoan")
        assert cur.fetchone()["total"] > 0


@pytest.mark.parametrize("payload", ["' OR '1'='1", "51A-12345'; DROP TABLE xe; --"])
def test_plate_search_sql_injection_does_not_change_database(actors, payload):
    result = actors["chu"].car_history_summary(payload)
    assert result == {"orders": [], "services": []}
    with giao_dich() as cur:
        cur.execute("SELECT COUNT(*) AS total FROM xe")
        assert cur.fetchone()["total"] > 0


def test_customer_name_sql_injection_is_stored_as_literal_text(actors):
    owner = actors["chu"]
    phone = "07" + str(uuid.uuid4().int % 10**10).zfill(10)
    customer = owner.save_catalog("khach_hang", {
        "ho_ten": "Khách '; DROP TABLE khach_hang; --", "so_dien_thoai": phone,
    })
    try:
        row = next(item for item in owner.catalog("khach_hang") if item["ma_kh"] == customer)
        assert "DROP TABLE" in row["ho_ten"].upper()
        with giao_dich() as cur:
            cur.execute("SELECT COUNT(*) AS total FROM khach_hang")
            assert cur.fetchone()["total"] > 0
    finally:
        with giao_dich() as cur:
            cur.execute("DELETE FROM khach_hang WHERE ma_kh=%s", (customer,))


def test_technician_cannot_change_part_prices_or_manage_invoices(actors, job):
    technician = actors["ktv1"]
    with pytest.raises(LoiNghiepVu, match="không có quyền"):
        technician.save_catalog("phu_tung", {
            "ten_phu_tung": "Phụ tùng bị sửa giá", "don_vi_tinh": "cái",
            "muc_ton_toi_thieu": 0, "don_gia_ban_hien_tai": 1, "dang_hoat_dong": True,
        }, job["part"])
    with pytest.raises(LoiNghiepVu, match="không có quyền"):
        technician.invoice(job["order"], 0, 0)
    assert not hasattr(technician, "xoa_hoa_don")