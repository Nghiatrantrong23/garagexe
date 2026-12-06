from datetime import timedelta
from decimal import Decimal

import pytest
from PyQt5.QtCore import Qt

from errors import LoiNghiepVu
from models.trang_thai import TrangThaiPhieu as P
from tests.conftest import approve
from tests.test_views import app
from views.catalog_pages import InventoryPage
from views.stock_dialogs import price_change


def test_receipts_group_payment_and_invoice_cancellation(job):
    ctrl = job["owner"]
    part, supplier = job["part"], job["supplier"]
    receipt = ctrl.purchase_many(supplier, [(part, 2, 50000), (1, 1, 1000)])
    header = next(r for r in ctrl.purchase_summary(supplier) if r["ma_phieu_nhap"] == receipt)
    assert (header["so_dong"], header["con_no"]) == (2, 101000)
    ctrl.update_purchase_payment(receipt, 30000)
    assert ctrl.purchase_detail(receipt)[0]["con_no"] == 71000
    with pytest.raises(LoiNghiepVu, match="chưa trả"):
        ctrl.cancel_purchase(receipt, "Nhập nhầm")

    second = ctrl.purchase(supplier, part, 1, 100000)
    line = ctrl.purchase_detail(second)[1][0]
    assert price_change(line["gia_truoc"], line["don_gia_nhap"]) == "+100% so với 50.000 đ"
    ctrl.cancel_purchase(second, "Nhập nhầm")
    assert ctrl.purchase_detail(second)[0]["huy_luc"] is not None
    restocked = next(r for r in ctrl.catalog("phu_tung") if r["ma_phu_tung"] == part)
    assert restocked["so_luong_ton"] == 2
    assert restocked["gia_von_binh_quan"] == restocked["don_gia_nhap_gan_nhat"] == Decimal(50000)


def test_requests_keep_status_after_cancel_and_link_purchase(job, actors):
    ctrl, order, part = job["owner"], job["order"], job["part"]
    approve(job)
    eta = ctrl.repair_clock() + timedelta(days=2)
    ctrl.set_handover_schedule(order, eta-timedelta(days=1), 0)
    actors["ktv1"].wait_for_parts(order, [part], eta)
    request = next(r for r in ctrl.parts_requests() if r["ma_psc"] == order)
    key = request["ma_yeu_cau"]
    assert request["ve_tre"] and request["stock_status"] == "Chờ đặt"
    ctrl.update_parts_request(key, "order", job["supplier"])
    assert next(r for r in ctrl.parts_requests() if r["ma_yeu_cau"] == key)["stock_status"] == "Đã đặt"
    with pytest.raises(LoiNghiepVu, match="chưa đủ"):
        ctrl.update_parts_request(key, "ready")
    receipt = ctrl.purchase_many(job["supplier"], [(part, 2, 30000)], request=key)
    ctrl.update_parts_request(key, "ready")
    assert receipt in ctrl.detail(order)["waiting"]["phieu_nhap"]
    assert next(r for r in ctrl.parts_requests() if r["ma_yeu_cau"] == key)["stock_status"] == "Hàng đã về"
    ctrl.update_parts_request(key, "cancel", reason="Khách dời lịch")
    assert ctrl.detail(order)["order"]["trang_thai_sua_chua"] == P.DA_DUYET_BAO_GIA
    assert next(r for r in ctrl.parts_requests() if r["ma_yeu_cau"] == key)["stock_status"] == "Đã hủy"


def test_inventory_shows_low_stock_badges_and_grouped_receipt(app, job):
    ctrl = job["owner"]
    receipt = ctrl.purchase_many(job["supplier"], [(job["part"], 1, 100000), (1, 1, 1000)])
    page = InventoryPage(ctrl)
    page.refresh()
    table = page.parts.table
    fields = {key: col for col, (key, _) in enumerate(table.columns)}
    index = next(i for i in range(table.rowCount()) if table.item(i, 0).data(Qt.UserRole)["ma_phu_tung"] == job["part"])
    assert table.item(index, 0).background().color().name() == "#fff2e2"
    assert table.item(index, fields["don_gia_ban_hien_tai"]).background().color().name() == "#fee2e2"
    assert table.item(index, fields["so_luong_ton"]).textAlignment() & Qt.AlignRight
    page.parts.stock_filter.setCurrentIndex(1)
    assert all(page.parts.low_stock(table.item(i, 0).data(Qt.UserRole)) for i in range(table.rowCount()) if not table.isRowHidden(i))
    page.setCurrentIndex(2)
    assert sum(page.receipts.item(i, 0).data(Qt.UserRole)["ma_phieu_nhap"] == receipt for i in range(page.receipts.rowCount())) == 1
    page.close()
