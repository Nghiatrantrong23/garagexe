from datetime import timedelta
from decimal import Decimal

import pytest
from PyQt5.QtCore import Qt

from db.connection import giao_dich
from errors import LoiNghiepVu
from tests.conftest import database_today, finish
from tests.test_views import app
from views.main_window import MainWindow
from views.report_exports import document_for, export_pdf, export_xlsx
from views.report_widgets import ReportPanel


def test_report_separates_invoice_cohort_from_cash_dates(job, actors):
    owner = job["owner"]
    today = database_today()
    before = owner.report(today, today)
    finish(job, actors)
    invoice = owner.invoice(job["order"], 0, 0)
    with giao_dich() as cur:
        cur.execute("UPDATE hoa_don SET ngay_lap_hd=CURRENT_DATE-1 WHERE ma_hoa_don=%s", (invoice,))
    owner.pay(invoice, 30000, "TIEN_MAT")
    data = owner.report(today, today)
    assert data["previous_period"] == (today - timedelta(days=1), today - timedelta(days=1))
    assert data["summary"]["invoiced"] == before["summary"]["invoiced"]
    assert data["summary"]["received"] == before["summary"]["received"] + 30000
    assert data["summary"]["cohort_paid"] == before["summary"]["cohort_paid"]
    assert data["previous"]["invoiced"] == before["previous"]["invoiced"] + 200000
    assert data["previous"]["cohort_paid"] == before["previous"]["cohort_paid"] + 30000
    assert data["previous"]["cohort_debt"] == before["previous"]["cohort_debt"] + 170000


def test_margin_requires_actual_cost_and_ready_queue_tracks_handover(job, actors):
    owner, order = job["owner"], job["order"]
    today = database_today()
    finish(job, actors)
    invoice = owner.invoice(order, 0, 0)

    def margin():
        return next(r for r in owner.report(today, today)["margins"] if r["ma_hoa_don"] == invoice)

    assert margin()["gia_von_phu_tung"] == 60000
    assert margin()["loi_nhuan"] is None
    with pytest.raises(LoiNghiepVu, match="không có quyền"):
        actors["tiepnhan"].record_labor_cost(invoice, 40000, "Bảng công")
    owner.record_labor_cost(invoice, 40000, "Bảng công ca kiểm thử")
    assert margin()["loi_nhuan"] == 100000
    owner.pay(invoice, 200000, "TIEN_MAT")
    assert next(r["san_sang_giao"] for r in owner.orders() if r["ma_psc"] == order)
    owner.handover(order, "Khách nhận", 1001)
    assert not next(r["san_sang_giao"] for r in owner.orders() if r["ma_psc"] == order)


def test_dashboard_card_routes_and_invalid_period(app, actors):
    window = MainWindow(actors["chu"].phien)
    page = window.pages[0]
    page.apply_preset("Hôm nay")
    page.refresh()
    assert page.selected_period() == (database_today(), database_today())
    page.start.setDate(page.end.date().addDays(1))
    assert "Ngày đến phải" in page.message.text()
    assert all(not b.isEnabled() for b in page.export_buttons)
    page.apply_preset("7 ngày")
    page.refresh()
    page.cards["low_stock"].click()
    assert page.tabs.currentWidget() is page.panels["low"][1]
    page.cards["debt"].click()
    assert window.stack.currentWidget().tabs.currentIndex() == 1
    page.cards["ready"].click()
    assert window.stack.currentWidget().overdue.currentIndex() == 2
    window.close()


def test_report_filter_sort_totals_and_file_exports(app, tmp_path):
    columns = [("name", "Dịch vụ"), ("amount", "Thực thu")]
    panel = ReportPanel(columns, "Chưa có dữ liệu", ("amount",), [("amount", "Thực thu")])
    panel.fill([{"name": "Dầu", "amount": Decimal(100)}, {"name": "=1+1", "amount": Decimal(20)}])
    panel.table.sortItems(1, Qt.AscendingOrder)
    assert [r["amount"] for r in panel.table.visible_rows()] == [20, 100]
    panel.column.setCurrentIndex(1)
    panel.search.setText("1+1")
    rows = panel.table.visible_rows()
    footer = panel.total_line(rows)
    assert len(rows) == 1 and "20 đ" in footer
    xlsx = tmp_path / "garage.xlsx"
    pdf = tmp_path / "garage.pdf"
    export_xlsx(xlsx, "Báo cáo Garage", "Kỳ thử", columns, rows, {"amount"}, footer)
    from openpyxl import load_workbook
    sheet = load_workbook(xlsx).active
    assert sheet["A4"].data_type == "s" and sheet["A4"].value == "=1+1"
    assert sheet["B4"].data_type == "n" and sheet["B4"].value == 20
    export_pdf(pdf, "Báo cáo Garage", document_for("Báo cáo Garage", "Kỳ thử", columns, rows,
                                                   {"amount"}, footer, panel.empty_text))
    assert pdf.read_bytes().startswith(b"%PDF")
