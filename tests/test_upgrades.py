from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from psycopg2.errors import UniqueViolation

from controllers.ctrl_xac_thuc import CtrlXacThuc
from db.connection import giao_dich
from errors import LoiNghiepVu
from models.nghiem_thu import CHECKLIST
from models.trang_thai import TrangThaiPhieu as P
from tests.conftest import approve, database_today, finish


def test_paid_invoice_keeps_vehicle_open_until_actual_handover(job, actors):
    c, order = job["owner"], job["order"]
    finish(job, actors)
    invoice = c.invoice(order, 0, 0)
    with pytest.raises(LoiNghiepVu, match="chủ garage duyệt"):
        actors["tiepnhan"].handover(order, "Khách", 1000)
    c.pay(invoice, 200000, "TIEN_MAT")
    assert c.detail(order)["order"]["trang_thai_sua_chua"] == P.CHO_BAN_GIAO
    with pytest.raises(LoiNghiepVu, match="đang có phiếu"):
        c.receive(job["plate"], 1100, "Xe vẫn ở xưởng", fuel_level="1/2 bình")
    with pytest.raises(LoiNghiepVu, match="ODO ra"):
        c.handover(order, "Khách", 999)
    c.handover(order, "Khách nhận xe", 1050)
    detail = c.detail(order)
    assert detail["order"]["trang_thai_sua_chua"] == P.DA_DONG
    assert detail["handover"]["nguoi_nhan"] == "Khách nhận xe"
    assert detail["handover"]["odo_ra"] == 1050
    with pytest.raises(LoiNghiepVu, match="ODO"):
        c.receive(job["plate"], 1049, "ODO lùi", fuel_level="1/2 bình")
    with pytest.raises(LoiNghiepVu, match="đã giao"):
        c.handover(order, "Giao lại", 1100)


def test_stop_bills_chosen_labor_and_only_unreturned_parts(job, actors):
    c, order = job["owner"], job["order"]
    detail = approve(job, qty=4)
    c.purchase(job["supplier"], job["part"], 5, 30000)
    c.issue(order, detail["parts"][0]["ma_ctbg"], 4)
    service = detail["services"][0]["ma_ctdv"]
    c.task_action(order, service, "assign", actors["ktv1"].phien.ma_nv)
    actors["ktv1"].task_action(order, service, "start")
    issue = c.detail(order)["used"][0]["ma_ctpt"]
    with pytest.raises(LoiNghiepVu, match="xác nhận"):
        c.stop_order(order, "Khách dừng", {service: 30000}, {issue: 1}, False)
    c.stop_order(order, "Khách dừng", {service: 30000}, {issue: 1}, True)
    detail = c.detail(order)
    assert detail["order"]["trang_thai_sua_chua"] == P.DUNG_SUA_CHUA
    assert detail["used"][0]["so_luong_thuc_dung"] == 3
    assert detail["services"][0]["thanh_tien"] == 100000
    assert detail["labor"][service] == 30000
    assert next(r["so_luong_ton"] for r in c.catalog("phu_tung") if r["ma_phu_tung"] == job["part"]) == 2
    invoice = c.invoice(order, 0, 0)
    assert next(r["tong_thanh_toan"] for r in c.invoices() if r["ma_hoa_don"] == invoice) == 180000


def test_inspection_records_checklist_and_requires_independent_technician(job, actors):
    c, order = job["owner"], job["order"]
    detail = approve(job)
    c.purchase(job["supplier"], job["part"], 5, 30000)
    c.issue(order, detail["parts"][0]["ma_ctbg"], 2)
    service = detail["services"][0]["ma_ctdv"]
    technician = actors["ktv1"]
    c.task_action(order, service, "assign", technician.phien.ma_nv)
    technician.task_action(order, service, "start")
    technician.task_action(order, service, "complete")
    with pytest.raises(LoiNghiepVu, match="mục kiểm tra"):
        technician.repair_action(order, "finish")
    checks = {key: True for key, _ in CHECKLIST}
    with pytest.raises(LoiNghiepVu, match="nghiệm thu chéo"):
        technician.repair_action(order, "finish", checks)
    inspector = actors["ktv2"]
    inspector.repair_action(order, "finish", checks, "Đã chạy thử")
    record = c.detail(order)["inspection"]
    assert record["ma_nv"] == inspector.phien.ma_nv
    assert record["nghiem_thu_luc"] and all(record[key] for key, _ in CHECKLIST)


def test_debt_due_date_keeps_original_age_and_updates_balance(job, actors):
    c = job["owner"]
    finish(job, actors)
    invoice = c.invoice(job["order"], 0, 0)

    def row():
        return next(r for r in c.invoices() if r["ma_hoa_don"] == invoice)

    assert row()["tinh_trang_no"] == "Chưa có hẹn trả"
    issued = row()["ngay_lap_hd"].date()
    c.set_due_date(invoice, issued)
    assert row()["han_tra"] == issued
    c.pay(invoice, 30000, "TIEN_MAT")
    assert row()["tuoi_no"] == (database_today() - issued).days
    assert row()["so_con_no"] == 170000
    with giao_dich() as cur:
        cur.execute("UPDATE hoa_don SET ngay_lap_hd=CURRENT_TIMESTAMP-INTERVAL '7 days',han_tra=CURRENT_DATE-1 WHERE ma_hoa_don=%s",
                    (invoice,))
    assert row()["tuoi_no"] == 7
    assert row()["tinh_trang_no"] == "Quá hạn"
    c.set_due_date(invoice, None)
    assert row()["tinh_trang_no"] == "Chưa có hẹn trả"


def test_multi_line_purchase_rolls_back_previous_valid_line(job, actors):
    c = actors["kho"]
    part = job["part"]
    invalid = 2147483647
    prior_receipts = len(c.purchases())
    prior_moves = len(c.stock_history()[0])
    with pytest.raises(LoiNghiepVu):
        c.purchase_many(job["supplier"], [(part, 2, 30000), (invalid, 1, 1)])
    assert next(r["so_luong_ton"] for r in c.catalog("phu_tung") if r["ma_phu_tung"] == part) == 0
    assert len(c.purchases()) == prior_receipts
    assert len(c.stock_history()[0]) == prior_moves
    other = job["owner"].save_catalog("phu_tung", {"ten_phu_tung": "Dòng nhập hai",
        "don_vi_tinh": "cái", "muc_ton_toi_thieu": 0, "don_gia_ban_hien_tai": 20, "dang_hoat_dong": True})
    receipt = c.purchase_many(job["supplier"], [(part, 2, 30000), (other, 3, 10)])
    rows = [r for r in c.purchases() if r["ma_phieu_nhap"] == receipt]
    assert len(rows) == 2
    assert all(r["tong_tien_nhap"] == 60030 for r in rows)


def test_stock_count_requires_owner_and_tracks_cost_from_verified_opening(job, actors):
    c, part = job["owner"], job["part"]
    with pytest.raises(LoiNghiepVu, match="không có quyền"):
        actors["kho"].stock_count(part, 0, 3, "Tồn đếm được", 10000)
    c.stock_count(part, 0, 3, "Tồn đếm được có chứng từ", 10000)
    with pytest.raises(LoiNghiepVu, match="đã thay đổi"):
        c.stock_count(part, 0, 2, "Số liệu cũ")
    c.purchase(job["supplier"], part, 2, 20000)
    current = next(r for r in c.catalog("phu_tung") if r["ma_phu_tung"] == part)
    assert current["so_luong_ton"] == 5
    assert current["gia_von_binh_quan"] == Decimal("14000")
    assert current["moc_gia_von_luc"]
    moves, counts = c.stock_history()
    assert next(r for r in counts if r["ma_phu_tung"] == part)["chenh_lech"] == 3
    assert {r["loai"] for r in moves if r["ma_phu_tung"] == part} == {"NHAP", "KIEM_KE"}


def test_discount_requires_exact_owner_approval_and_keeps_vat_on_invoice(job, actors):
    c, order = job["owner"], job["order"]
    reception = actors["tiepnhan"]
    finish(job, actors)
    previous = c.invoice_settings()
    try:
        c.save_invoice_settings(8, 10)
        with pytest.raises(LoiNghiepVu, match="vượt ngưỡng"):
            reception.invoice(order, 30000)
        reception.request_discount(order, 30000, 8, "Khách có thỏa thuận")
        request = c.detail(order)["discount_approval"]["ma_duyet"]
        with pytest.raises(LoiNghiepVu, match="không có quyền"):
            reception.approve_discount(order, request)
        c.approve_discount(order, request)
        with pytest.raises(LoiNghiepVu, match="vượt ngưỡng"):
            reception.invoice(order, 30001)
        invoice = reception.invoice(order, 30000)
        c.save_invoice_settings(9, 15)
        row = next(r for r in c.invoices() if r["ma_hoa_don"] == invoice)
        assert row["thue_suat"] == 8 and row["tong_thanh_toan"] == 183600
        assert row["ma_duyet_giam"] == request and row["nguoi_duyet_giam"]
    finally:
        c.save_invoice_settings(previous["vat_mac_dinh"], previous["nguong_giam_pct"])


def test_overdue_delivery_disappears_after_handover(job, actors):
    c, order = job["owner"], job["order"]
    finish(job, actors)
    detail = c.detail(order)["order"]
    with giao_dich() as cur:
        cur.execute("UPDATE phieu_tiep_nhan SET ngay_tiep_nhan=CURRENT_TIMESTAMP-INTERVAL '2 days' WHERE ma_phieu_tn=%s",
                    (detail["ma_phieu_tn"],))
    with giao_dich() as cur:
        cur.execute("UPDATE phieu_sua_chua SET hen_giao_luc=LOCALTIMESTAMP-INTERVAL '1 day',muc_uu_tien=2 WHERE ma_psc=%s",
                    (order,))
    assert c.detail(order)["order"]["qua_hen"] is True
    invoice = c.invoice(order, 0, 0)
    c.pay(invoice, 200000, "TIEN_MAT")
    report = c.report(database_today(), database_today())
    assert any(r["ma_psc"] == order for r in report["overdue"])
    c.handover(order, "Người nhận", 1000)
    assert c.detail(order)["order"]["qua_hen"] is False
    report = c.report(database_today(), database_today())
    assert not any(r["ma_psc"] == order for r in report["overdue"])
    assert any(r["ten_dich_vu"] == "Dịch vụ kiểm thử" and r["tien_cong"] >= 100000 for r in report["services"])
    assert any(r["ky_thuat_vien"] == actors["ktv1"].phien.ho_ten and r["tien_cong"] >= 100000 for r in report["technicians"])


def test_vin_normalized_for_application_and_database(job):
    c = job["owner"]
    car = next(r for r in c.catalog("xe") if r["bien_so"] == job["plate"])
    c.save_catalog("xe", {**car, "so_khung": " jhm- 0123456789abcd "}, car["bien_so"])
    assert next(r["so_khung"] for r in c.catalog("xe") if r["bien_so"] == car["bien_so"]) == "JHM0123456789ABCD"
    with pytest.raises(LoiNghiepVu, match="VIN"):
        c.save_catalog("xe", {**car, "bien_so": "VIN-TEST-01", "so_khung": "JHM0123456789ABCD"})
    with pytest.raises(UniqueViolation):
        with giao_dich() as cur:
            cur.execute("INSERT INTO xe(bien_so,ma_kh,ma_hang_xe,so_khung) VALUES (%s,%s,%s,%s)",
                        ("VIN-TEST-02", car["ma_kh"], car["ma_hang_xe"], " jhm-0123456789abcd"))
    c.save_catalog("xe", {**car, "bien_so": "VIN-TEST-03", "so_khung": " - "})
    assert next(r["so_khung"] for r in c.catalog("xe") if r["bien_so"] == "VIN-TEST-03") is None


def test_change_own_password_requires_current_password(actors):
    owner = actors["chu"]
    role = next(r["id"] for r in owner.options("vai_tro") if r["label"] == "NHAN_VIEN_KHO")
    owner.save_user({"ho_ten": "Nhân viên đổi mật khẩu", "so_dien_thoai": "0909999876",
        "ma_vai_tro": role, "ten_dang_nhap": "self_password", "trang_thai_lam_viec": True}, "test-old")
    auth = CtrlXacThuc()
    session = auth.dang_nhap("self_password", "test-old")
    with pytest.raises(LoiNghiepVu, match="hiện tại không đúng"):
        auth.doi_mat_khau(session, "incorrect", "test-new", "test-new")
    with pytest.raises(LoiNghiepVu, match="không khớp"):
        auth.doi_mat_khau(session, "test-old", "test-new", "different")
    auth.doi_mat_khau(session, "test-old", "test-new", "test-new")
    with pytest.raises(LoiNghiepVu, match="Sai tên"):
        auth.dang_nhap("self_password", "test-old")
    assert auth.dang_nhap("self_password", "test-new").ma_nv == session.ma_nv
