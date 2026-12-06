import os
from decimal import Decimal
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt5.QtGui import QFontDatabase
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QDialog, QMessageBox

from models.danh_muc import CATALOGS
from tests.conftest import approve, finish
from views.catalog_pages import CatalogTabs, InventoryPage
from views.finance_pages import InvoiceDialog
from views.main_window import MainWindow
from views.repair_pages import RepairPage, _ReceiveDialog
from views.style import STYLE
from views.workflow_dialogs import handover_form
from views.widgets import FormDialog, display


@pytest.fixture(scope="session")
def app():
    instance = QApplication.instance() or QApplication([])
    if not QFontDatabase().families():
        # Plugin offscreen trên Windows không tự nạp font hệ thống.
        for name in ("segoeui.ttf", "segoeuib.ttf", "segoeuisl.ttf"):
            path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / name
            if path.exists():
                QFontDatabase.addApplicationFont(str(path))
    instance.setStyle("Fusion")
    instance.setStyleSheet(STYLE)
    return instance


def test_all_role_pages_load_without_errors(app, actors, monkeypatch, tmp_path):
    errors = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: errors.append(args[2]))
    snapshots = Path(os.getenv("GARAGE_SCREENSHOTS", str(tmp_path)))
    snapshots.mkdir(parents=True, exist_ok=True)
    for name, ctrl in actors.items():
        window = MainWindow(ctrl.phien)
        window.show()
        for index in range(len(window.entries)):
            window.open_page(index)
            page = window.pages[index]
            if isinstance(page, (CatalogTabs, InventoryPage)):
                for tab in range(page.count()):
                    page.setCurrentIndex(tab)
                    page.refresh()
            app.processEvents()
        if name == "chu":
            window.open_page(0)
            app.processEvents()
            assert window.grab().save(str(snapshots / "garage-dashboard.png"))
        if name != "chu":
            assert "Nhân viên & phân quyền" not in [label for label, _ in window.entries]
        window.close()
    assert errors == []


def test_form_keeps_invalid_data_open_and_saves_valid_customer(app, actors):
    ctrl = actors["chu"]
    dialog = FormDialog(None, "Thêm khách", CATALOGS["khach_hang"]["fields"], lambda data: ctrl.save_catalog("khach_hang", data))
    dialog.inputs["ho_ten"].setText("Khách từ biểu mẫu")
    dialog.inputs["so_dien_thoai"].setText("abc")
    dialog.save()
    assert dialog.result() != QDialog.Accepted
    assert "điện thoại" in dialog.error.text()
    dialog.inputs["so_dien_thoai"].setText("0908887776")
    dialog.save()
    assert dialog.result() == QDialog.Accepted
    assert dialog.result_value


def test_form_displays_and_accepts_vietnamese_number_format(app):
    form = FormDialog(None, "Dòng phụ tùng nhập kho", [
        ("price", "Đơn giá nhập (đ)", "money", True), ("qty", "Số lượng", "int", True),
        ("year", "Năm sản xuất", "year", True),
    ], lambda data: data, {"price": 100000, "qty": 1000, "year": 2026})
    price = form.inputs["price"]
    assert price.text() == "100.000"
    assert form.inputs["qty"].text() == "1.000"
    assert form.inputs["year"].text() == "2026"

    for text in ("100000,50", "100.000,50"):
        editor = price.lineEdit()
        editor.selectAll()
        QTest.keyClicks(editor, text)
        price.interpretText()
        assert form.data()["price"] == Decimal("100000.50")
        assert price.text() == display(form.data()["price"]) == "100.000,50"


def test_repair_page_updates_quote_controls(app, job, tmp_path):
    dialog = RepairPage(None, job["owner"], job["order"])
    assert dialog.primary.text() == "Gửi báo giá"
    approve(job)
    dialog.refresh()
    assert dialog.primary.text() == "Nghiệm thu kỹ thuật"
    assert dialog.add_service.isHidden()
    assert dialog.parts.rowCount() == 1
    dialog.show()
    app.processEvents()
    snapshots = Path(os.getenv("GARAGE_SCREENSHOTS", str(tmp_path)))
    snapshots.mkdir(parents=True, exist_ok=True)
    assert dialog.grab().save(str(snapshots / "garage-repair.png"))
    dialog.close()


def test_repair_detail_opens_in_main_stack_and_returns_to_list(app, job):
    window = MainWindow(job["owner"].phien)
    index = next(i for i, (label, _) in enumerate(window.entries) if label == "Sửa chữa & xuất kho")
    window.nav.setCurrentRow(index)
    listing = window.stack.currentWidget()
    listing.show_order(job["order"])
    page = window.stack.currentWidget()
    assert isinstance(page, RepairPage) and not page.isWindow()
    assert len(page.steps) == 6
    window.open_page(index)
    assert window.stack.currentWidget() is listing
    window.close()


def test_invoice_stays_in_repair_stack_until_vehicle_is_delivered(app, job, actors):
    ctrl, order = job["owner"], job["order"]
    finish(job, actors)
    invoice_id = ctrl.invoice(order, 0, 0)
    window = MainWindow(ctrl.phien)
    window.open_repair(order)
    repair = window.stack.currentWidget()
    repair.open_invoice()
    invoice = window.stack.currentWidget()
    assert isinstance(invoice, InvoiceDialog) and not invoice.isWindow()
    assert not invoice.handover_button.isEnabled() and invoice.handover_button.toolTip()
    ctrl.pay(invoice_id, 200000, "TIEN_MAT")
    invoice.refresh()
    assert invoice.handover_button.isEnabled()
    ctrl.handover(order, "Khách nhận xe", 1005)
    assert ctrl.detail(order)["handover"]["nguoi_nhan"] == "Khách nhận xe"
    invoice.reject()
    assert window.stack.currentWidget() is repair
    assert repair.steps[-1][0].property("step") == "done"
    repair.open_invoice()
    invoice = window.stack.currentWidget()
    window.open_page(0)
    assert window.stack.indexOf(invoice) == -1
    window.close()


def test_repair_keeps_diagnosis_and_billing_columns_visible_in_narrow_window(app, job):
    page = RepairPage(None, job["owner"], job["order"])
    page.resize(700, 660)
    page.show()
    app.processEvents()
    assert page.diagnosis_button.width() >= page.diagnosis_button.sizeHint().width()
    assert page.services.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff
    assert {"tien_tinh", "trang_thai_cong_viec"} <= {key for key, _ in page.services.columns}
    page.close()


def test_receive_dialog_shows_legacy_odo_but_blocks_above_cap(app, job, actors, monkeypatch):
    ctrl, order, plate = job["owner"], job["order"], job["plate"]
    finish(job, actors)
    invoice = ctrl.invoice(order, 0, 0)
    ctrl.pay(invoice, 200000, "TIEN_MAT")
    ctrl.handover(order, "Khách nhận xe", 10_000_000)

    messages = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: messages.append(args[2]))
    dialog = _ReceiveDialog(None, ctrl)
    dialog.plate_combo.setCurrentIndex(dialog.plate_combo.findData(plate))
    assert dialog.odo_spin.value() == 10_000_000
    assert dialog.odo_spin.text() == "10.000.000"
    assert "10.000.000" in dialog.odo_warn.text()
    assert "thấp hơn" not in dialog.odo_warn.text()
    dialog.condition_edit.setPlainText("Kiểm tra xe định kỳ")
    dialog.fuel_combo.setCurrentIndex(1)
    dialog.odo_spin.setValue(999_999)
    dialog._submit()
    assert dialog.result_order_id is None
    assert "thấp hơn" in dialog.odo_warn.text()

    dialog.odo_spin.setValue(10_000_001)
    dialog._submit()
    assert dialog.result() != QDialog.Accepted
    assert dialog.result_order_id is None
    assert messages == []


def test_invoice_dialog_shows_outstanding_and_updates_after_payment(app, job, actors):
    ctrl = job["owner"]
    finish(job, actors)
    invoice = ctrl.invoice(job["order"], 0, 0)
    dialog = InvoiceDialog(None, ctrl, invoice)
    assert dialog.pay_button.isEnabled()
    assert "200.000" in dialog.total.text()
    ctrl.pay(invoice, 200000, "TIEN_MAT")
    dialog.refresh()
    assert not dialog.pay_button.isEnabled()
    assert dialog.payments.rowCount() == 1
    assert dialog.handover_button.isEnabled()
    handover = handover_form(dialog, ctrl, dialog.repair)
    handover.inputs["recipient"].setText("Khách đến nhận")
    handover.inputs["odo"].setValue(1005)
    handover.save()
    dialog.refresh()
    assert not dialog.handover_button.isEnabled()
    assert dialog.repair["handover"]["nguoi_nhan"] == "Khách đến nhận"
    dialog.close()
