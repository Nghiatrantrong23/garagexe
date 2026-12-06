"""Hằng số trạng thái (khớp CHECK trong schema.sql, SM-01, SM-02).
Luôn dùng các enum này, không gõ chuỗi trạng thái rải rác trong code."""
from enum import Enum


class TrangThaiPhieu(str, Enum):
    CHO_BAO_GIA = "CHO_BAO_GIA"
    CHO_DUYET_BAO_GIA = "CHO_DUYET_BAO_GIA"
    DA_DUYET_BAO_GIA = "DA_DUYET_BAO_GIA"
    DANG_SUA_CHUA = "DANG_SUA_CHUA"
    CHO_PHU_TUNG = "CHO_PHU_TUNG"
    CHO_DUYET_BO_SUNG = "CHO_DUYET_BO_SUNG"
    HOAN_THANH_KY_THUAT = "HOAN_THANH_KY_THUAT"
    DUNG_SUA_CHUA = "DUNG_SUA_CHUA"
    CHO_BAN_GIAO = "CHO_BAN_GIAO"
    DA_GIAO_CON_NO = "DA_GIAO_CON_NO"
    DA_DONG = "DA_DONG"
    DA_HUY = "DA_HUY"
    KHACH_TU_CHOI = "KHACH_TU_CHOI"


TERMINAL_REPAIR_STATES = tuple(state.value for state in (
    TrangThaiPhieu.DA_DONG, TrangThaiPhieu.DA_HUY, TrangThaiPhieu.DA_GIAO_CON_NO, TrangThaiPhieu.KHACH_TU_CHOI,
))


class TrangThaiTiepNhan(str, Enum):
    DANG_XU_LY = "DANG_XU_LY"
    DA_DONG = "DA_DONG"


class TrangThaiCongViec(str, Enum):
    CHO_THUC_HIEN = "CHO_THUC_HIEN"
    DANG_THUC_HIEN = "DANG_THUC_HIEN"
    HOAN_THANH = "HOAN_THANH"


class TrangThaiHoaDon(str, Enum):
    CHUA_THANH_TOAN = "CHUA_THANH_TOAN"
    THANH_TOAN_MOT_PHAN = "THANH_TOAN_MOT_PHAN"
    DA_THANH_TOAN = "DA_THANH_TOAN"


class TrangThaiLichHen(str, Enum):
    CHO_XAC_NHAN = "cho_xac_nhan"
    DA_XAC_NHAN = "da_xac_nhan"
    DA_TIEP_NHAN = "da_tiep_nhan"
    DA_HUY = "da_huy"

class PhuongThucThanhToan(str, Enum):
    TIEN_MAT = "TIEN_MAT"
    CHUYEN_KHOAN = "CHUYEN_KHOAN"
    THE = "THE"


class LoaiBienDongKho(str, Enum):
    NHAP = "NHAP"
    XUAT = "XUAT"
    HOAN_TRA = "HOAN_TRA"
    KIEM_KE = "KIEM_KE"
    HUY_NHAP = "HUY_NHAP"


class VaiTro(str, Enum):
    CHU_GARAGE = "CHU_GARAGE"
    TIEP_NHAN = "TIEP_NHAN"
    KY_THUAT_VIEN = "KY_THUAT_VIEN"
    NHAN_VIEN_KHO = "NHAN_VIEN_KHO"
