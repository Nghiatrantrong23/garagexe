from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from db.connection import giao_dich
from errors import LoiNghiepVu, XacNhanHenGan
from models.nghiem_thu import CHECKLIST
from models.repair_detail import MAINTENANCE_CHECKS, default_delivery, financial_summary
from models.trang_thai import TrangThaiPhieu as P
from tests.conftest import approve, database_today, finish


def test_duplicate_service_updates_only_pending_and_supplement_needs_approval(job):
    c, order, service = job["owner"], job["order"], job["service"]
    c.add_quote(order, "service", service, 1)
    with pytest.raises(LoiNghiepVu, match="đã có"):
        c.add_quote(order, "service", service, 1)
    c.add_quote(order, "service", service, 2, merge=True)
    assert [(r["so_luong"], r["thanh_tien"]) for r in c.detail(order)["services"]] == [(3, 300000)]
    c.diagnosis(order, "Kiểm tra hệ thống")
    c.quote_action(order, "send")
    c.quote_action(order, "approve")
    with pytest.raises(LoiNghiepVu, match="đã duyệt"):
        c.add_quote(order, "service", service, 1, merge=True, additional=True)
    second = c.save_catalog("dich_vu", {"ten_dich_vu": "Công phát sinh", "don_gia_cong_hien_tai": 20000,
        "dang_hoat_dong": True})
    with pytest.raises(LoiNghiepVu, match="bổ sung"):
        c.add_quote(order, "service", second, 1)
    c.add_quote(order, "service", second, 1, additional=True)
    data = c.detail(order)
    assert data["order"]["trang_thai_sua_chua"] == P.CHO_DUYET_BO_SUNG
    assert financial_summary(data)["approved"] == 300000
    assert financial_summary(data)["labor"] == 0


def test_delivery_time_checks_clock_and_requires_confirmation(job, actors):
    c, order = job["owner"], job["order"]
    assert default_delivery(datetime(2026, 11, 13, 16, 30)) == datetime(2026, 11, 13, 17, 30)
    assert default_delivery(datetime(2026, 11, 13, 16, 31)) == datetime(2026, 11, 14, 17, 30)
    now = c.repair_clock()
    with pytest.raises(LoiNghiepVu, match="quá khứ"):
        c.set_handover_schedule(order, now-timedelta(minutes=1), 0, confirmed=True)
    with pytest.raises(XacNhanHenGan):
        c.set_handover_schedule(order, now+timedelta(minutes=30), 0)
    c.set_handover_schedule(order, now+timedelta(minutes=30), 0, confirmed=True)
    finish(job, actors)
    with pytest.raises(LoiNghiepVu, match="trước khi nghiệm thu"):
        c.set_handover_schedule(order, now+timedelta(hours=2), 0)


def test_intake_checks_delivery_before_creating_order(job):
    c, order, plate = job["owner"], job["order"], job["plate"]
    c.quote_action(order, "cancel", "Tiếp nhận lại")
    now = c.repair_clock()
    with pytest.raises(LoiNghiepVu, match="quá khứ"):
        c.receive(plate, 1000, "Tiếp nhận lại", fuel_level="1/2 bình", due_date=now-timedelta(minutes=1), confirmed=True)
    due = now+timedelta(minutes=30)
    with pytest.raises(XacNhanHenGan):
        c.receive(plate, 1000, "Tiếp nhận lại", fuel_level="1/2 bình", due_date=due)
    assert [r["ma_psc"] for r in c.orders() if r["bien_so"] == plate] == [order]
    new_order = c.receive(plate, 1000, "Tiếp nhận lại", fuel_level="1/2 bình", due_date=due, confirmed=True)
    assert c.detail(new_order)["order"]["hen_giao_luc"] == due


def test_inspection_drafts_invoice_until_front_desk_finalizes(job, actors):
    c, order = job["owner"], job["order"]
    today = database_today()
    totals_before = c.report(today, today)["summary"]
    detail = finish(job, actors)
    draft = detail["invoice_draft"]
    assert draft["tong_tien_hang"] == 200000 and detail["invoice"] is None
    invoice = draft["ma_hoa_don"]
    assert invoice not in {row["ma_hoa_don"] for row in c.invoices()}
    assert c.report(today, today)["summary"]["invoiced"] == totals_before["invoiced"]
    with pytest.raises(LoiNghiepVu, match="chốt hóa đơn"):
        c.pay(invoice, 1, "TIEN_MAT")
    c.return_part(order, detail["used"][0]["ma_ctpt"], 1, "Phụ tùng chưa dùng")
    detail = c.detail(order)
    assert detail["invoice_draft"]["tong_tien_hang"] == 150000
    assert c.invoice(order, 10000, 8) == invoice
    assert c.detail(order)["invoice_draft"] is None
    assert c.detail(order)["invoice"]["tong_thanh_toan"] == 151200


def test_parts_wait_links_receipt_shifts_deadline_and_excludes_wait_from_hours(job, actors):
    c, order = job["owner"], job["order"]
    data = approve(job)
    service = data["services"][0]["ma_ctdv"]
    ktv = actors["ktv1"]
    c.task_action(order, service, "assign", ktv.phien.ma_nv)
    ktv.task_action(order, service, "start")
    assert next(x for x in c.options("ktv") if x["id"] == ktv.phien.ma_nv)["busy"] == 1
    deadline = c.repair_clock()+timedelta(days=1)
    c.set_handover_schedule(order, deadline, 0)
    ktv.wait_for_parts(order, [job["part"]], deadline)
    with giao_dich() as cur:
        cur.execute("UPDATE phieu_sua_chua SET cap_nhat_hen_luc=LOCALTIMESTAMP-interval '4 hours' WHERE ma_psc=%s", (order,))
        cur.execute("UPDATE yeu_cau_nhap_sua_chua SET bat_dau_luc=LOCALTIMESTAMP-interval '2 hours' WHERE ma_psc=%s", (order,))
        cur.execute("UPDATE chi_tiet_dich_vu SET bat_dau_luc=LOCALTIMESTAMP-interval '3 hours' WHERE ma_ctdv=%s", (service,))
    assert c.detail(order)["order"]["hen_hieu_luc"] >= deadline+timedelta(hours=2)
    with pytest.raises(LoiNghiepVu, match="chưa đủ"):
        ktv.repair_action(order, "resume")
    receipt = c.purchase(job["supplier"], job["part"], 2, 30000)
    waiting = c.detail(order)["waiting"]
    assert receipt in waiting["phieu_nhap"]
    assert not next(r for r in c.pending_parts() if r["ma_psc"] == order)["con_thieu"]
    ktv.repair_action(order, "resume")
    c.issue_all(order)
    ktv.task_action(order, service, "complete")
    data = c.detail(order)
    assert data["waiting"]["ket_thuc_luc"] is not None
    assert data["order"]["hen_hieu_luc"] >= deadline+timedelta(hours=2)
    assert abs(data["services"][0]["gio_thuc_te"]-Decimal(1)) <= Decimal("0.02")


def test_maintenance_checklist_cost_breakdown_and_handover_reminder(job, actors):
    c, order = job["owner"], job["order"]
    c.save_catalog("dich_vu", {"ten_dich_vu": "Bảo dưỡng định kỳ mẫu", "don_gia_cong_hien_tai": 100000,
        "thoi_gian_dinh_muc_gio": "1.5", "dang_hoat_dong": True}, job["service"])
    data = approve(job)
    c.purchase(job["supplier"], job["part"], 2, 30000)
    c.issue_all(order)
    line = data["services"][0]["ma_ctdv"]
    tech = actors["ktv1"]
    c.task_action(order, line, "assign", tech.phien.ma_nv)
    tech.task_action(order, line, "start")
    tech.task_action(order, line, "complete")
    checks = {key: True for key, _ in CHECKLIST}
    with pytest.raises(LoiNghiepVu, match="mục kiểm tra"):
        c.repair_action(order, "finish", checks)
    c.repair_action(order, "finish", {**checks, **{key: True for key, _ in MAINTENANCE_CHECKS}},
                    evidence=[("xe.mp4", "video/mp4", b"video test fixture")])
    c.warranty(order, "service", line, 3, 5000)
    assert c.detail(order)["inspection"]["reset_nhac_bao_duong"] is True
    assert c.detail(order)["services"][0]["gio_dinh_muc"] == Decimal("1.5")
    assert c.detail(order)["services"][0]["bao_hanh_thang"] == 3
    evidence = c.detail(order)["evidence"][0]["ma_bang_chung"]
    assert bytes(c.attachment(order, evidence)["noi_dung"]) == b"video test fixture"
    c.return_part(order, c.detail(order)["used"][0]["ma_ctpt"], 1, "Chưa dùng")
    invoice = c.invoice(order, 10000, 8)
    totals = financial_summary(c.detail(order))
    assert totals["total"] == 151200 and totals["vat"] == 11200
    assert totals["approved"] == 200000 and totals["difference"] == -48800
    c.pay(invoice, 151200, "TIEN_MAT")
    c.handover(order, "Khách nhận", 1050, maintenance_months=3)
    handover = c.detail(order)["handover"]
    assert handover["bao_duong_tiep_odo"] == 6050
    assert 89 <= (handover["bao_duong_tiep_ngay"] - handover["giao_luc"].date()).days <= 92
