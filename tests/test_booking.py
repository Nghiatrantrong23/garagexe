from datetime import time, timedelta
import uuid

import pytest

from errors import LoiNghiepVu
from models.trang_thai import TrangThaiLichHen as LH
from tests.conftest import database_today


def test_booking_conflict_capacity_and_cancellation(actors):
    ctrl = actors["chu"]
    day = database_today() + timedelta(days=20)
    technician = actors["ktv1"].phien.ma_nv
    first = ctrl.tao_lich_hen("51A-12345", None, "Khách đặt lịch", "0901234567", day, time(9),
                              "Kiểm tra hệ thống phanh", technician, LH.DA_XAC_NHAN.value)
    with pytest.raises(LoiNghiepVu, match="Kỹ thuật viên đã có lịch"):
        ctrl.tao_lich_hen("51A-12346", None, "Khách trùng thợ", "0901234568", day, time(9),
                          "Kiểm tra động cơ", technician, LH.DA_XAC_NHAN.value)

    ctrl.tao_lich_hen("51A-12347", None, "Khách thứ hai", "0901234569", day, time(9),
                      "Bảo dưỡng định kỳ")
    ctrl.tao_lich_hen("51A-12348", None, "Khách thứ ba", "0901234570", day, time(9),
                      "Kiểm tra điều hòa")
    with pytest.raises(LoiNghiepVu, match="đã đủ 3 xe"):
        ctrl.tao_lich_hen("51A-12349", None, "Khách vượt công suất", "0901234571", day, time(9),
                          "Kiểm tra gầm")

    ctrl.huy_lich_hen(first)
    rows = ctrl.lay_danh_sach_lich_hen(day, LH.DA_HUY.value)
    assert any(row["ma_lich_hen"] == first for row in rows)


def test_receive_from_confirmed_booking_is_atomic(actors):
    ctrl = actors["chu"]
    token = uuid.uuid4().hex
    customer = ctrl.save_catalog("khach_hang", {
        "ho_ten": "Khách lịch hẹn", "so_dien_thoai": "08" + str(int(token[:10], 16) % 10**10).zfill(10),
    })
    plate = "LH-" + token[:8].upper()
    ctrl.save_catalog("xe", {
        "bien_so": plate, "ma_kh": customer, "ma_hang_xe": ctrl.options("hang_xe")[0]["id"],
        "doi_xe": "Xe lịch hẹn",
    })
    booking = ctrl.tao_lich_hen(
        plate, customer, "Khách lịch hẹn", "0912345678", database_today() + timedelta(days=1), time(10, 30),
        "Kiểm tra tiếng ồn và rung", actors["ktv2"].phien.ma_nv, LH.DA_XAC_NHAN.value,
    )
    order = ctrl.tiep_nhan_tu_lich_hen(
        booking, 1200, "Kiểm tra tiếng ồn và rung", fuel_level="1/2 bình",
    )
    saved = ctrl.lay_lich_hen(booking)
    assert saved["trang_thai"] == LH.DA_TIEP_NHAN.value
    assert saved["ma_psc"] == order
    assert ctrl.detail(order)["order"]["bien_so"] == plate
    with pytest.raises(LoiNghiepVu, match="đã xác nhận"):
        ctrl.tiep_nhan_tu_lich_hen(booking, 1201, "Không được nhận lần hai", fuel_level="1/2 bình")