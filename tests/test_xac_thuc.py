"""Test CtrlXacThuc trên CSDL thật (cần đã chạy schema.sql và seed.sql).
Chạy: GARAGE_DB_NAME=garage pytest -v"""
import pytest

from controllers.ctrl_xac_thuc import CtrlXacThuc
from db.connection import giao_dich
from errors import LoiNghiepVu


@pytest.fixture
def ctrl():
    return CtrlXacThuc()


def test_dang_nhap_thanh_cong(ctrl):
    phien = ctrl.dang_nhap("tiepnhan", "123456")
    assert phien.ten_vai_tro == "TIEP_NHAN"
    assert phien.ho_ten


def test_sai_mat_khau(ctrl):
    with pytest.raises(LoiNghiepVu, match="Sai tên đăng nhập hoặc mật khẩu"):
        ctrl.dang_nhap("tiepnhan", "sai-mat-khau")


def test_khong_ton_tai_tai_khoan(ctrl):
    with pytest.raises(LoiNghiepVu, match="Sai tên đăng nhập hoặc mật khẩu"):
        ctrl.dang_nhap("khong_co_user", "123456")


def test_tai_khoan_bi_khoa(ctrl):
    with giao_dich() as cur:
        cur.execute("UPDATE tai_khoan SET trang_thai_khoa = TRUE WHERE ten_dang_nhap = 'ktv2'")
    try:
        with pytest.raises(LoiNghiepVu, match="vô hiệu hóa"):
            ctrl.dang_nhap("ktv2", "123456")
    finally:
        with giao_dich() as cur:
            cur.execute("UPDATE tai_khoan SET trang_thai_khoa = FALSE WHERE ten_dang_nhap = 'ktv2'")


def test_nhan_vien_nghi_viec(ctrl):
    with giao_dich() as cur:
        cur.execute("UPDATE nhan_vien SET trang_thai_lam_viec = FALSE WHERE so_dien_thoai = '0900000004'")
    try:
        with pytest.raises(LoiNghiepVu, match="vô hiệu hóa"):
            ctrl.dang_nhap("ktv2", "123456")
    finally:
        with giao_dich() as cur:
            cur.execute("UPDATE nhan_vien SET trang_thai_lam_viec = TRUE WHERE so_dien_thoai = '0900000004'")
