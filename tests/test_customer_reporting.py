from datetime import datetime, time, timedelta

import pytest

from db.connection import giao_dich
from errors import LoiNghiepVu, XacNhanODOCao
from models.nghiem_thu import CHECKLIST
from models.trang_thai import TERMINAL_REPAIR_STATES
from tests.conftest import database_today, finish


def test_plate_variants_and_transfer_preserve_customer_history(job):
    c, old_plate, order = job["owner"], job["plate"], job["order"]
    vehicle = next(r for r in c.catalog("xe") if r["bien_so"] == old_plate)
    c.change_plate(old_plate, "70a-345.67", "Sửa biển bị nhập nhầm")
    assert c.detail(order)["order"]["bien_so"] == "70A-345.67"
    for plate in ("70A34567", "70a-345.67", "70A 345 67"):
        with pytest.raises(LoiNghiepVu, match="Biển số|Thông tin đã tồn tại"):
            c.save_catalog("xe", {**vehicle,"bien_so":plate})
        with pytest.raises(LoiNghiepVu, match="phiếu tiếp nhận mở"):
            c.receive(plate, 1200, "Kiểm tra xe", fuel_level="E (Rỗng)")
    new_customer = c.save_catalog("khach_hang", {"ho_ten":"Người mua xe"})
    c.save_catalog("xe", {**vehicle,"bien_so":"70A-345.67","ma_kh":new_customer}, "70A-345.67")
    assert next(r for r in c.orders() if r["ma_psc"]==order)["ma_kh"] == job["customer"]


def test_intake_odometer_fuel_and_invalid_note(job):
    c, order, plate = job["owner"], job["order"], job["plate"]
    c.quote_action(order, "cancel", "Nhập lại thông tin")
    for odo in (0,-1,999,10_000_000):
        with pytest.raises(LoiNghiepVu, match="ODO"):
            c.receive(plate, odo, "Kiểm tra xe", fuel_level="1/2 bình")
    with pytest.raises(LoiNghiepVu, match="nhiên liệu"):
        c.receive(plate, 1000, "Kiểm tra xe")
    for note in ("abcde","aaaaa"):
        with pytest.raises(LoiNghiepVu, match="Mô tả"):
            c.receive(plate,1000,note,fuel_level="1/2 bình")
    with pytest.raises(XacNhanODOCao):
        c.receive(plate,500000,"Kiểm tra xe",fuel_level="1/2 bình")
    assert c.receive(plate,500000,"Kiểm tra xe",fuel_level="1/2 bình",odo_confirmed=True)


def test_vietnam_day_boundary_and_workshop_count(job, actors):
    c, order = job["owner"],job["order"]
    today = database_today()
    yesterday = today-timedelta(days=1)
    finish(job,actors)
    invoice = c.invoice(order,0,0)
    before_midnight = datetime.combine(yesterday,time(23,30))
    after_midnight = datetime.combine(today,time(0,30))
    for intake_at,invoice_at in ((before_midnight,after_midnight),(after_midnight,before_midnight)):
        with giao_dich() as cur:
            cur.execute("UPDATE phieu_tiep_nhan SET ngay_tiep_nhan=%s FROM phieu_sua_chua p WHERE p.ma_phieu_tn=phieu_tiep_nhan.ma_phieu_tn AND p.ma_psc=%s", (intake_at,order))
            cur.execute("UPDATE hoa_don SET ngay_lap_hd=%s WHERE ma_hoa_don=%s", (invoice_at,invoice))
        report = c.report(intake_at.date(),intake_at.date())
        assert report["clock"]["zone"] == "Asia/Ho_Chi_Minh"
        assert any(row["ma_psc"]==order for row in report["intakes"])
        assert all(row["ma_hoa_don"]!=invoice for row in report["margins"])
        assert any(row["ma_hoa_don"]==invoice for row in c.report(invoice_at.date(),invoice_at.date())["margins"])
        assert report["summary"]["active"] == len(report["workshop"]) == sum(
            row["trang_thai_sua_chua"] not in TERMINAL_REPAIR_STATES for row in c.orders())
    c.pay(invoice,200000,"CHUYEN_KHOAN")
    check_day = database_today()
    month_start = check_day.replace(day=1)
    annual = c.report(check_day-timedelta(days=364),check_day)
    assert annual["summary"]["received"] >= 200000
    assert any(row["ngay"]==check_day and row["chuyen_khoan"]>=200000 for row in annual["cash"])
    future = c.report(check_day+timedelta(days=2),check_day+timedelta(days=5))
    assert future["summary"]["invoice_count"]==0 and future["summary"]["received"]==0
    assert c.report(month_start,check_day)["summary"] == c.report(month_start,check_day)["summary"]


def test_customer_edit_rejects_stale_values(job, actors):
    c = job["owner"]
    customer = next(row for row in c.catalog("khach_hang") if row["ma_kh"]==job["customer"])
    actors["tiepnhan"].save_catalog("khach_hang", {**customer,"dia_chi":"15 Nguyễn Huệ","_original":customer}, job["customer"])
    with pytest.raises(LoiNghiepVu,match="đã được người khác"):
        c.save_catalog("khach_hang", {**customer,"dia_chi":"20 Nguyễn Huệ","_original":customer}, job["customer"])


def test_intake_persists_vehicle_inspection_and_oil_job(job):
    c = job["owner"]
    c.quote_action(job["order"], "cancel", "Lập biên bản mới")
    order = c.receive(job["plate"], 1200, "Khách yêu cầu thay dầu", fuel_level="1/4 bình", exterior="Xước nhẹ",
                      assets="Thẻ gửi xe", inspection={"driver":"Người mang xe","keys":2,"keep_parts":True,
                      "damage":["Trầy xước"],"signature":b"\x89PNG\r\n\x1a\n", "oil_service":True,
                      "photos":[("anh-xe.png","image/png",b"fixture")]})
    detail = c.detail(order)
    assert detail["order"]["tai_san_de_lai"] == "Thẻ gửi xe"
    assert detail["order"]["nguoi_mang_xe"] == "Người mang xe"
    assert detail["order"]["hu_hong"] == ["Trầy xước"]
    assert detail["order"]["so_chia_khoa"] == 2 and detail["order"]["giu_phu_tung_cu"]
    assert detail["services"][0]["ten_dich_vu"] == "Thay dầu động cơ" and not detail["services"][0]["da_duyet"]
    with giao_dich() as cur:
        cur.execute("SELECT ten_tep FROM anh_bien_ban_tiep_nhan WHERE ma_phieu_tn=%s", (detail["order"]["ma_phieu_tn"],))
        assert cur.fetchone()["ten_tep"] == "anh-xe.png"


def test_margin_without_parts_uses_estimate_then_manual_cost(job, actors):
    c, order = job["owner"],job["order"]
    service = c.save_catalog("dich_vu", {"ten_dich_vu":"Công định mức", "don_gia_cong_hien_tai":100000,
                                         "thoi_gian_dinh_muc_gio":2,"dang_hoat_dong":True})
    c.diagnosis(order,"Kiểm tra định mức")
    c.add_quote(order,"service",service,1)
    c.quote_action(order,"send")
    c.quote_action(order,"approve")
    line = c.detail(order)["services"][0]["ma_ctdv"]
    worker = actors["ktv1"]
    c.task_action(order,line,"assign",worker.phien.ma_nv)
    worker.task_action(order,line,"start")
    worker.task_action(order,line,"complete")
    c.repair_action(order,"finish",{key:True for key,_ in CHECKLIST})
    invoice = c.invoice(order,0,0)
    day = database_today()
    def margin():
        return next(r for r in c.report(day,day)["margins"] if r["ma_hoa_don"]==invoice)
    c.save_labor_rate(20000)
    try:
        row = margin()
        assert row["gia_von_phu_tung"]==0 and row["tam_tinh"] and row["loi_nhuan"]==60000
        c.record_labor_cost(invoice,30000,"Bảng công đã duyệt")
        assert margin()["loi_nhuan"]==70000 and not margin()["tam_tinh"]
    finally:
        with giao_dich() as cur:
            cur.execute("UPDATE cau_hinh_hoa_don SET don_gia_gio_tho=NULL WHERE id")
