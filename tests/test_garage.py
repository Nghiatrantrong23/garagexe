from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest

from db.connection import giao_dich
from errors import LoiNghiepVu
from models.trang_thai import TrangThaiPhieu as P
from tests.conftest import approve, database_today, finish


def stock(owner, part):
    return next(r["so_luong_ton"] for r in owner.catalog("phu_tung") if r["ma_phu_tung"] == part)


def test_receive_is_atomic_and_duplicate_rejected(job):
    c = job["owner"]
    detail = c.detail(job["order"])
    assert detail["order"]["trang_thai_sua_chua"] == P.CHO_BAO_GIA
    assert len(detail["history"]) == 1
    with pytest.raises(LoiNghiepVu, match="đang có phiếu"):
        c.receive(job["plate"], 1001, "Tiếp nhận trùng", fuel_level="1/2 bình")
    assert sum(row["bien_so"] == job["plate"] for row in c.orders()) == 1


def test_cancel_releases_vehicle_and_enforces_odo(job):
    c = job["owner"]
    c.quote_action(job["order"], "cancel", "Khách không sửa")
    with pytest.raises(LoiNghiepVu, match="ODO"):
        c.receive(job["plate"], 999, "ODO lùi", fuel_level="1/2 bình")
    new_order = c.receive(job["plate"], 1100, "Nhận lại xe", fuel_level="1/2 bình")
    assert new_order != job["order"]


def test_quote_locks_prices_and_blocks_invalid_workflow(job):
    c, order = job["owner"], job["order"]
    with pytest.raises(LoiNghiepVu):
        c.quote_action(order, "send")
    detail = approve(job)
    assert detail["order"]["trang_thai_sua_chua"] == P.DA_DUYET_BAO_GIA
    c.save_catalog("dich_vu", {"ten_dich_vu": "Giá mới", "don_gia_cong_hien_tai": 900000, "dang_hoat_dong": True}, job["service"])
    assert c.detail(order)["services"][0]["don_gia_cong_thoi_diem"] == 100000
    with pytest.raises(LoiNghiepVu):
        c.remove_quote(order, "service", detail["services"][0]["ma_ctdv"])
    with pytest.raises(LoiNghiepVu):
        c.invoice(order, 0, 0)
    with pytest.raises(LoiNghiepVu, match="hoàn thành tất cả"):
        c.repair_action(order, "finish")


def test_stock_issue_return_and_rollback(job):
    c, order = job["owner"], job["order"]
    detail = approve(job)
    quote = detail["parts"][0]["ma_ctbg"]
    with pytest.raises(LoiNghiepVu, match="Tồn kho"):
        c.issue(order, quote, 1)
    c.purchase(job["supplier"], job["part"], 5, 30000)
    c.issue(order, quote, 2)
    assert stock(c, job["part"]) == 3
    with pytest.raises(LoiNghiepVu, match="vượt báo giá"):
        c.issue(order, quote, 1)
    issued = c.detail(order)["used"][0]
    c.return_part(order, issued["ma_ctpt"], 1, "Dư một cái")
    assert stock(c, job["part"]) == 4
    assert c.detail(order)["used"][0]["thanh_tien_thuc"] == 50000
    with pytest.raises(LoiNghiepVu, match="vượt số lượng"):
        c.return_part(order, issued["ma_ctpt"], 2, "Vượt số lượng")
    assert stock(c, job["part"]) == 4


def test_technician_cannot_modify_others_task(job, actors):
    c, order = job["owner"], job["order"]
    detail = approve(job)
    line = detail["services"][0]["ma_ctdv"]
    c.task_action(order, line, "assign", actors["ktv1"].phien.ma_nv)
    with pytest.raises(LoiNghiepVu, match="phân công cho mình"):
        actors["ktv2"].task_action(order, line, "start")
    actors["ktv1"].task_action(order, line, "start")
    with pytest.raises(LoiNghiepVu, match="Không đổi người"):
        c.task_action(order, line, "assign", actors["ktv2"].phien.ma_nv)
    actors["ktv1"].task_action(order, line, "complete")
    with pytest.raises(LoiNghiepVu, match="xuất đủ"):
        c.repair_action(order, "finish")


def test_supplement_requires_approval_and_can_be_rejected(job):
    c, order = job["owner"], job["order"]
    approve(job)
    c.add_quote(order, "part", job["part"], 1, additional=True)
    detail = c.detail(order)
    assert detail["order"]["trang_thai_sua_chua"] == P.CHO_DUYET_BO_SUNG
    assert detail["parts"][-1]["da_duyet"] is False
    c.quote_action(order, "reject_supplement", "Khách từ chối")
    assert len(c.detail(order)["parts"]) == 1
    c.add_quote(order, "part", job["part"], 1, additional=True)
    c.quote_action(order, "approve", "Đồng ý bổ sung")
    assert all(r["da_duyet"] for r in c.detail(order)["parts"])


def test_full_workflow_net_parts_vat_partial_payment_and_debt(job, actors):
    c, order = job["owner"], job["order"]
    detail = finish(job, actors)
    assert detail["order"]["ngay_hoan_thanh_thuc_te"]
    c.return_part(order, detail["used"][0]["ma_ctpt"], 1, "Phụ tùng thừa")
    invoice = c.invoice(order, 10000, 8)
    row = next(r for r in c.invoices() if r["ma_hoa_don"] == invoice)
    assert row["tong_tien_hang"] == 150000  # 100k tiền công + 1 phụ tùng 50k
    assert row["thue_vat"] == 11200
    assert row["tong_thanh_toan"] == 151200
    with pytest.raises(LoiNghiepVu, match="đã phát hành"):
        c.return_part(order, detail["used"][0]["ma_ctpt"], 1, "Không được sửa hóa đơn")
    with pytest.raises(LoiNghiepVu, match="vượt số còn nợ"):
        c.pay(invoice, 200000, "TIEN_MAT")
    c.pay(invoice, 100000, "TIEN_MAT")
    assert c.detail(order)["order"]["trang_thai_sua_chua"] == P.HOAN_THANH_KY_THUAT
    with pytest.raises(LoiNghiepVu, match="không có quyền"):
        actors["tiepnhan"].deliver_debt(invoice, "Không đủ quyền")
    c.deliver_debt(invoice, "Khách thanh toán phần còn lại ngày mai")
    assert c.detail(order)["order"]["trang_thai_sua_chua"] == P.HOAN_THANH_KY_THUAT
    actors["tiepnhan"].handover(order, "Khách kiểm thử", 1100)
    assert c.detail(order)["order"]["trang_thai_sua_chua"] == P.DA_GIAO_CON_NO
    c.receive(job["plate"], 1100, "Nhận xe lần mới sau bàn giao", fuel_level="1/2 bình")
    c.pay(invoice, 51200, "CHUYEN_KHOAN")
    assert c.detail(order)["order"]["trang_thai_sua_chua"] == P.DA_DONG
    assert len(c.payments(invoice)) == 2
    report = c.report(database_today(), database_today())["summary"]
    assert report["received"] >= 151200


def test_zero_total_invoice_waits_for_delivery_and_rejects_duplicate(job, actors):
    c = job["owner"]
    finish(job, actors)
    invoice = c.invoice(job["order"], 200000, 0)
    assert c.detail(job["order"])["order"]["trang_thai_sua_chua"] == P.CHO_BAN_GIAO
    assert next(r for r in c.invoices() if r["ma_hoa_don"] == invoice)["so_con_no"] == 0
    with pytest.raises(LoiNghiepVu):
        c.invoice(job["order"], 0, 0)


def test_currency_rounding_to_cents(job, actors):
    c = job["owner"]
    finish(job, actors)
    invoice = c.invoice(job["order"], Decimal("0.05"), Decimal("8.25"))
    row = next(r for r in c.invoices() if r["ma_hoa_don"] == invoice)
    assert row["thue_vat"] == Decimal("16500.00")
    assert row["tong_thanh_toan"] == Decimal("216499.95")


@pytest.mark.parametrize("value", ["NaN", "Infinity", -1, "0.001"])
def test_reject_invalid_money(value, actors):
    with pytest.raises(LoiNghiepVu):
        actors["chu"].invoice(1, value, 0)


def test_permissions_apply_in_controller(actors):
    for name, action in [("ktv1", lambda c: c.invoices()), ("kho", lambda c: c.users()),
        ("tiepnhan", lambda c: c.report(database_today(), database_today())),
        ("ktv1", lambda c: c.save_catalog("dich_vu", {})),
        ("tiepnhan", lambda c: c.purchase(1, 1, 1, 1))]:
        with pytest.raises(LoiNghiepVu, match="không có quyền"):
            action(actors[name])


def test_cannot_disable_own_owner_account(actors):
    c = actors["chu"]
    owner = next(r for r in c.users() if r["ma_nv"] == c.phien.ma_nv)
    owner["trang_thai_khoa"] = True
    with pytest.raises(LoiNghiepVu, match="Không thể tự khóa"):
        c.save_user(owner, "", c.phien.ma_nv)
    assert c.users()


def test_stale_session_revoked(actors):
    from controllers.ctrl_garage import CtrlGarage
    from controllers.ctrl_xac_thuc import CtrlXacThuc
    owner = actors["chu"]
    role = next(r for r in owner.options("vai_tro") if r["label"] == "NHAN_VIEN_KHO")
    user = {"ho_ten": "Nhân viên tạm", "so_dien_thoai": "0909999999", "email": None,
        "ten_dang_nhap": "session_test", "ma_vai_tro": role["id"], "trang_thai_lam_viec": True, "trang_thai_khoa": False}
    user_id = owner.save_user(user, "123456")
    temporary = CtrlGarage(CtrlXacThuc().dang_nhap("session_test", "123456"))
    assert temporary.catalog("phu_tung")
    user["trang_thai_khoa"] = True
    owner.save_user(user, "", user_id)
    with pytest.raises(LoiNghiepVu, match="vô hiệu hóa"):
        temporary.catalog("phu_tung")


def test_concurrent_payments_cannot_overcollect(job, actors):
    c = job["owner"]
    finish(job, actors)
    invoice = c.invoice(job["order"], 0, 0)

    def pay():
        try:
            c.pay(invoice, 200000, "TIEN_MAT")
            return True
        except LoiNghiepVu:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: pay(), range(2))) == [False, True]
    assert sum(row["so_tien_thu"] for row in c.payments(invoice)) == 200000


def test_concurrent_issues_cannot_exceed_quote(job):
    c, order = job["owner"], job["order"]
    detail = approve(job, qty=1)
    c.purchase(job["supplier"], job["part"], 2, 30000)
    quote = detail["parts"][0]["ma_ctbg"]

    def issue():
        try:
            c.issue(order, quote, 1)
            return True
        except LoiNghiepVu:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: issue(), range(2))) == [False, True]
    assert stock(c, job["part"]) == 1
    assert len(c.detail(order)["used"]) == 1
