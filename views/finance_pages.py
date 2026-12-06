from html import escape
from datetime import date

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QComboBox, QDialog, QHBoxLayout, QLabel, QTabWidget, QVBoxLayout, QWidget

from models.trang_thai import PhuongThucThanhToan as Payment, TrangThaiPhieu as P, VaiTro as V
from views.widgets import CenteredDialog, DataTable, FormDialog, button, display, print_preview, run, table_html, toolbar
from views.workflow_dialogs import handover_form


INVOICE_COLUMNS = [("ma_hoa_don", "Hóa đơn"), ("ma_psc", "Phiếu SC"), ("bien_so", "Biển số"),
    ("ho_ten", "Khách hàng"), ("ngay_lap_hd", "Ngày lập"), ("tong_thanh_toan", "Tổng thanh toán (đ)"),
    ("tong_da_thu", "Đã thu (đ)"), ("so_con_no", "Còn nợ (đ)"), ("trang_thai_thanh_toan", "Trạng thái"),
    ("han_tra", "Hẹn trả"), ("tuoi_no", "Tuổi nợ (ngày)"), ("tinh_trang_no", "Tình trạng nợ")]
PAYMENT_COLUMNS = [("ma_thanh_toan", "Lần thu"), ("ngay_thanh_toan", "Ngày thu"),
    ("so_tien_thu", "Số tiền (đ)"), ("phuong_thuc", "Phương thức"), ("ho_ten", "Người thu"), ("ghi_chu", "Ghi chú")]
ITEM_COLUMNS = [("name", "Dịch vụ / phụ tùng"), ("qty", "Số lượng"), ("price", "Đơn giá (đ)"), ("total", "Thành tiền (đ)")]


class InvoicesPage(QWidget):
    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        self.rows = []
        self.customer = None
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        invoices = QWidget()
        invoice_layout = QVBoxLayout(invoices)
        row, self.search = toolbar(invoice_layout, "Tìm hóa đơn, biển số, khách hàng…")
        self.debt_filter = QComboBox()
        self.debt_filter.addItems(["Tất cả hóa đơn", "Còn nợ", "Quá hạn", "Chưa có hẹn trả"])
        self.debt_filter.currentIndexChanged.connect(self.apply_filters)
        row.addWidget(self.debt_filter)
        button("Chi tiết / thu tiền", self.open_invoice, row, True)
        button("Tải lại", self.refresh, row)
        button("Bỏ lọc khách", self.clear_customer, row)
        self.table = DataTable(INVOICE_COLUMNS)
        self.search.textChanged.connect(self.table.filter)
        self.table.doubleClicked.connect(lambda _: run(self, self.open_invoice))
        invoice_layout.addWidget(self.table)
        self.customer_label = QLabel()
        invoice_layout.addWidget(self.customer_label)
        note = QLabel("Tuổi nợ tính từ ngày lập hóa đơn. Quá hạn khi đã qua ngày hẹn trả và còn số dư.")
        note.setWordWrap(True)
        invoice_layout.addWidget(note)
        self.tabs.addTab(invoices, "Hóa đơn")
        debts = QWidget()
        debt_layout = QVBoxLayout(debts)
        debt_bar, self.debt_search = toolbar(debt_layout, "Tìm khách hoặc số điện thoại…")
        button("Xem khoản nợ của khách", self.open_customer, debt_bar, True)
        button("Tải lại", self.refresh, debt_bar)
        self.debts = DataTable([("ho_ten", "Khách hàng"), ("so_dien_thoai", "Điện thoại"), ("invoices", "Hóa đơn còn nợ"),
                               ("balance", "Tổng còn nợ (đ)"), ("late", "Quá hạn (đ)"), ("unset", "Chưa có hẹn trả")])
        self.debts.doubleClicked.connect(lambda _: run(self, self.open_customer))
        self.debt_search.textChanged.connect(self.debts.filter)
        debt_layout.addWidget(self.debts)
        self.tabs.addTab(debts, "Công nợ theo khách")
        layout.addWidget(self.tabs)

    def refresh(self):
        self.rows = self.ctrl.invoices()
        groups = {}
        for row in self.rows:
            if row["so_con_no"] <= 0:
                continue
            group = groups.setdefault(row["ma_kh"], {key: row[key] for key in ("ma_kh", "ho_ten", "so_dien_thoai")})
            group["invoices"] = group.get("invoices", 0) + 1
            group["balance"] = group.get("balance", 0) + row["so_con_no"]
            group["late"] = group.get("late", 0) + (row["so_con_no"] if row["tinh_trang_no"] == "Quá hạn" else 0)
            group["unset"] = group.get("unset", 0) + int(row["han_tra"] is None)
        self.debts.fill(list(groups.values()))
        self.apply_filters()

    def apply_filters(self, *_):
        rows = self.rows
        if self.customer:
            rows = [r for r in rows if r["ma_kh"] == self.customer["ma_kh"]]
        index = self.debt_filter.currentIndex()
        if index:
            rows = [r for r in rows if r["so_con_no"] > 0]
        if index in (2, 3):
            rows = [r for r in rows if r["tinh_trang_no"] == self.debt_filter.currentText()]
        self.table.fill(rows)
        self.customer_label.setText("Đang xem khách " + self.customer["ho_ten"] if self.customer else "")

    def open_customer(self):
        self.customer = self.debts.selected()
        self.search.clear()
        self.debt_filter.setCurrentIndex(1)
        self.apply_filters()
        self.tabs.setCurrentIndex(0)

    def clear_customer(self):
        self.customer = None
        self.apply_filters()

    def open_debts(self):
        self.debt_search.clear()
        self.refresh()
        self.tabs.setCurrentIndex(1)

    def open_invoice(self):
        InvoiceDialog(self, self.ctrl, self.table.selected()["ma_hoa_don"]).exec_()
        self.refresh()


class InvoiceDialog(CenteredDialog):
    def __init__(self, parent, ctrl, invoice_id, back=None):
        super().__init__(parent)
        self.back = back
        if back is not None:
            self.setWindowFlags(Qt.Widget)
        self.ctrl, self.invoice_id = ctrl, invoice_id
        self.setWindowTitle(f"Hóa đơn #{invoice_id}")
        self.resize(1000, 640)
        layout = QVBoxLayout(self)
        self.title = QLabel()
        self.title.setObjectName("pageTitle")
        self.title.setTextFormat(0)
        self.info = QLabel()
        self.info.setTextFormat(0)
        self.info.setWordWrap(True)
        layout.addWidget(self.title)
        layout.addWidget(self.info)
        self.total = QLabel()
        self.total.setObjectName("totalLabel")
        self.total.setWordWrap(True)
        layout.addWidget(self.total)
        tabs = QTabWidget()
        self.payments = DataTable(PAYMENT_COLUMNS)
        self.items = DataTable(ITEM_COLUMNS)
        tabs.addTab(self.items, "Hạng mục")
        tabs.addTab(self.payments, "Lịch sử thu tiền")
        layout.addWidget(tabs)
        row = QHBoxLayout()
        self.pay_button = button("Thu tiền", self.pay, row, True)
        self.due_button = button("Hẹn trả nợ", self.set_due, row)
        self.debt_button = button("Duyệt giao còn nợ", self.deliver, row)
        self.debt_button.setVisible(ctrl.allowed(V.CHU_GARAGE))
        self.handover_button = button("Giao xe", self.handover, row)
        button("In hóa đơn", self.print_invoice, row)
        button("Tải lại", self.refresh, row)
        row.addStretch()
        button("Quay lại phiếu" if back else "Đóng", back or self.accept, row)
        layout.addLayout(row)
        self.refresh()

    def reject(self):
        if self.back:
            run(self, self.back)
        else:
            super().reject()

    def refresh(self):
        self.invoice_data = next(row for row in self.ctrl.invoices() if row["ma_hoa_don"] == self.invoice_id)
        hd = self.invoice_data
        self.repair = self.ctrl.detail(hd["ma_psc"])
        self.payment_rows = self.ctrl.payments(self.invoice_id)
        self.title.setText(f"Hóa đơn #{self.invoice_id:05d} · {hd['bien_so']} · {display(hd['trang_thai_thanh_toan'])}")
        self.info.setText(f"{hd['ho_ten']} · Phiếu sửa chữa #{hd['ma_psc']} · Lập lúc {display(hd['ngay_lap_hd'])}\n"
            f"Tiền hàng {display(hd['tong_tien_hang'])} đ · Giảm giá {display(hd['tien_giam_gia'])} đ · VAT {display(hd['thue_suat'])}% = {display(hd['thue_vat'])} đ\n"
            f"Hẹn trả {display(hd['han_tra'])} · {hd['tinh_trang_no']} · Tuổi nợ {display(hd['tuoi_no'])} ngày")
        approval = self.repair["debt_approval"]
        if approval:
            self.info.setText(self.info.text() + f"\nDuyệt giao còn nợ: {approval['nhan_vien']} · {display(approval['duyet_luc'])} · {approval['ly_do']}")
        if hd["nguoi_duyet_giam"]:
            self.info.setText(self.info.text() + f"\nDuyệt giảm giá: {hd['nguoi_duyet_giam']} · {display(hd['duyet_giam_luc'])}")
        self.total.setText(f"Tổng thanh toán: {display(hd['tong_thanh_toan'])} đ     |     Đã thu: {display(hd['tong_da_thu'])} đ     |     Còn nợ: {display(hd['so_con_no'])} đ")
        self.payments.fill(self.payment_rows)
        self.items.fill(self.invoice_items())
        self.pay_button.setEnabled(hd["so_con_no"] > 0)
        self.pay_button.setToolTip("Hóa đơn đã thu đủ." if not self.pay_button.isEnabled() else "")
        self.due_button.setEnabled(hd["so_con_no"] > 0)
        self.due_button.setToolTip(self.pay_button.toolTip())
        state = self.repair["order"]["trang_thai_sua_chua"]
        waiting = state in (P.HOAN_THANH_KY_THUAT, P.DUNG_SUA_CHUA)
        self.debt_button.setEnabled(hd["so_con_no"] > 0 and waiting and not approval)
        self.handover_button.setEnabled(state == P.CHO_BAN_GIAO or waiting and bool(approval))
        self.debt_button.setToolTip("Chỉ duyệt khi xe chưa giao, hóa đơn còn nợ và chưa được duyệt." if not self.debt_button.isEnabled() else "")
        self.handover_button.setToolTip("Cần thu đủ hoặc được chủ garage duyệt giao còn nợ." if waiting and not approval
                                       else "Xe đã giao." if not self.handover_button.isEnabled() else "")

    def handover(self):
        if handover_form(self, self.ctrl, self.repair).exec_() == QDialog.Accepted:
            self.refresh()

    def set_due(self):
        dialog = FormDialog(self, "Hẹn trả nợ", [("enabled", "Có ngày hẹn trả", "bool", False),
            ("due", "Ngày hẹn trả", "date", False)],
            lambda d: self.ctrl.set_due_date(self.invoice_id, d["due"] if d["enabled"] else None),
            {"enabled": True, "due": self.invoice_data["han_tra"] or date.today()})
        if dialog.exec_() == QDialog.Accepted:
            self.refresh()

    def pay(self):
        fields = [("amount", "Số tiền thu (đ)", "money", True), ("method", "Phương thức", "method", True),
                  ("note", "Ghi chú", "memo", False)]
        dialog = FormDialog(self, "Thu tiền hóa đơn", fields,
            lambda d: self.ctrl.pay(self.invoice_id, d["amount"], d["method"], d["note"]),
            {"amount": self.invoice_data["so_con_no"], "method": Payment.TIEN_MAT.value},
            {"method": [{"id": method.value, "label": method.value} for method in Payment]})
        if dialog.exec_() == QDialog.Accepted:
            self.refresh()

    def deliver(self):
        dialog = FormDialog(self, "Duyệt bàn giao xe khi còn nợ", [("note", "Lý do / thỏa thuận trả nợ", "memo", True)],
            lambda d: self.ctrl.deliver_debt(self.invoice_id, d["note"]))
        if dialog.exec_() == QDialog.Accepted:
            self.refresh()

    def invoice_items(self):
        repair = self.repair
        service_rows = []
        for row in repair["services"]:
            amount = repair["labor"].get(row["ma_ctdv"], 0)
            if amount > 0:
                stopped = bool(repair["stop"])
                service_rows.append({"name": row["ten_dich_vu"] + (" · công chốt" if stopped else ""),
                    "qty": 1 if stopped else row["so_luong"],
                    "price": amount if stopped else row["don_gia_cong_thoi_diem"], "total": amount})
        part_rows = [{"name": r["ten_phu_tung"], "qty": r["so_luong_thuc_dung"], "price": r["don_gia_ban_thoi_diem"], "total": r["thanh_tien_thuc"]}
                     for r in repair["used"] if r["so_luong_thuc_dung"] > 0]
        return service_rows + part_rows

    def print_invoice(self):
        hd = self.invoice_data
        content = f"<p>Ngày lập: {escape(display(hd['ngay_lap_hd']))}<br/>Khách hàng: {escape(hd['ho_ten'])}<br/>Biển số: {escape(hd['bien_so'])}</p>"
        content += table_html(ITEM_COLUMNS, self.invoice_items())
        content += "".join(f"<p><b>{label}:</b> {escape(display(hd[key]))} đ</p>" for key, label in [
            ("tong_tien_hang", "Tiền hàng"), ("tien_giam_gia", "Giảm giá"), ("thue_vat", "VAT"),
            ("tong_thanh_toan", "Tổng thanh toán"), ("tong_da_thu", "Đã thu"), ("so_con_no", "Còn nợ")])
        if hd["so_con_no"] > 0:
            due = display(hd["han_tra"]) if hd["han_tra"] else "Chưa có hẹn trả"
            content += f"<p><b>Hẹn trả:</b> {escape(due)}</p>"
        content += "<h3>Lịch sử thu tiền</h3>" + table_html(PAYMENT_COLUMNS, self.payment_rows)
        content += "<br/><p>Khách hàng ký tên ____________________ &nbsp;&nbsp; Người lập ____________________</p>"
        print_preview(self, f"Hóa đơn #{self.invoice_id:05d}", content)
