from html import escape

from PyQt5.QtWidgets import QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QVBoxLayout

from errors import LoiNghiepVu
from models.trang_thai import VaiTro as V
from views.widgets import CenteredDialog, DataTable, FormDialog, button, display, print_preview, table_html


def purchase_status(row):
    if row["huy_luc"]:
        return "Đã hủy"
    if row["da_thanh_toan"] is None:
        return "Chưa đối chiếu"
    if not row["con_no"]:
        return "Đã trả đủ"
    return "Còn nợ" if row["da_thanh_toan"] else "Chưa trả"


def price_change(previous, current):
    if previous is None or previous == current:
        return ""
    if previous == 0:
        return f"Từ {display(previous)} lên {display(current)} đ"
    ratio = (current-previous)*100/previous
    return f"{ratio:+.0f}% so với {display(previous)} đ" if abs(ratio) >= 30 else ""


class PurchaseDialog(CenteredDialog):
    def __init__(self, parent, ctrl, request_rows=()):
        super().__init__(parent)
        self.ctrl = ctrl
        self.request = request_rows[0]["ma_yeu_cau"] if request_rows else None
        self.request_parts = {r["ma_phu_tung"]: r for r in request_rows}
        self.lines = {}
        self.setWindowTitle("Phiếu nhập kho")
        self.resize(800, 540)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.supplier = QComboBox()
        self.supplier.addItem("Chọn nhà cung cấp…", None)
        for option in ctrl.options("nha_cung_cap"):
            self.supplier.addItem(option["label"], option["id"])
        if request_rows:
            preferred = self.supplier.findData(request_rows[0]["ma_ncc_du_kien"])
            if preferred >= 0:
                self.supplier.setCurrentIndex(preferred)
        self.note = QLineEdit()
        self.note.setMaxLength(2000)
        self.paid = QCheckBox("Đã trả đủ khi nhập")
        form.addRow("Nhà cung cấp", self.supplier)
        form.addRow("Ghi chú", self.note)
        form.addRow("Thanh toán", self.paid)
        layout.addLayout(form)
        actions = QHBoxLayout()
        button("Thêm dòng phụ tùng", self.edit, actions, True)
        button("Sửa dòng", lambda: self.edit(self.table.selected()), actions)
        button("Bỏ dòng", self.remove, actions)
        actions.addStretch()
        layout.addLayout(actions)
        self.table = DataTable([("label", "Phụ tùng"), ("qty", "Số lượng"),
            ("price", "Đơn giá nhập (đ)"), ("total", "Thành tiền (đ)"), ("warning", "So với cùng NCC")], numeric=True)
        layout.addWidget(self.table)
        self.total = QLabel()
        self.total.setObjectName("totalLabel")
        layout.addWidget(self.total)
        if request_rows:
            hint = QLabel("Số lượng cần nhập: " + ", ".join(f"{r['ten_phu_tung']} × {display(r['can_nhap'])}" for r in request_rows))
            hint.setWordWrap(True)
            layout.addWidget(hint)
        footer = QHBoxLayout()
        footer.addStretch()
        self.save_button = button("Lưu phiếu nhập", self.save, footer, True)
        button("Hủy", self.reject, footer)
        layout.addLayout(footer)
        self.supplier.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        supplier = self.supplier.currentData()
        for line in self.lines.values():
            last = self.ctrl.last_purchase_price(supplier, line["part"]) if supplier else None
            line["warning"] = price_change(last, line["price"])
        self.table.fill(list(self.lines.values()))
        self.total.setText(f"{len(self.lines)} dòng · Tổng {display(sum(r['total'] for r in self.lines.values()))} đ")
        self.save_button.setEnabled(bool(self.lines))

    def edit(self, current=None):
        options = self.ctrl.options("phu_tung")
        if self.request is not None:
            options = [opt for opt in options if opt["id"] in self.request_parts]
            choices = [opt for opt in options if opt["id"] not in self.lines]
            if current is None and choices:
                part = choices[0]["id"]
                values = {"part": part, "qty": max(1, self.request_parts[part]["can_nhap"]),
                          "price": self.ctrl.last_purchase_price(self.supplier.currentData(), part)}
            else:
                values = current
        else:
            values = current
        labels = {option["id"]: option["label"] for option in options}
        original = current["part"] if current else None

        def save_line(data):
            part = data["part"]
            if part in self.lines and part != original:
                raise LoiNghiepVu("Phụ tùng đã có trong phiếu. Chọn Sửa dòng để đổi số lượng.")
            if data["qty"] <= 0:
                raise LoiNghiepVu("Số lượng nhập phải lớn hơn 0.")
            if original is not None:
                self.lines.pop(original)
            self.lines[part] = {**data, "label": labels.get(part, str(part)),
                                "total": data["qty"] * data["price"]}

        form = FormDialog(self, "Dòng phụ tùng nhập kho", [
            ("part", "Phụ tùng", "phu_tung", True),
            ("qty", "Số lượng", "int", True), ("price", "Đơn giá nhập (đ)", "money", True)],
            save_line, values or {"qty": 1}, {"phu_tung": options})
        if form.exec_() == QDialog.Accepted:
            self.refresh()

    def remove(self):
        self.lines.pop(self.table.selected()["part"])
        self.refresh()

    def save(self):
        self.refresh()
        rows = [(r["part"], r["qty"], r["price"]) for r in self.lines.values()]
        warnings = [line for line in self.lines.values() if line["warning"]]
        if warnings and QMessageBox.question(self, "Kiểm tra giá nhập",
                "Giá nhập chênh lệch ít nhất 30% hoặc giá cũ bằng 0:\n" + "\n".join(
                    f"{line['label']}: {line['warning']}" for line in warnings) + "\nLưu phiếu nhập?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        paid = sum(qty * price for _, qty, price in rows) if self.paid.isChecked() else 0
        self.ctrl.purchase_many(self.supplier.currentData(), rows, self.note.text(), paid=paid, request=self.request)
        self.accept()


class PurchaseDetailDialog(CenteredDialog):
    COLUMNS = [("ten_phu_tung", "Phụ tùng"), ("don_vi_tinh", "Đơn vị"), ("so_luong_nhap", "Số lượng"),
               ("don_gia_nhap", "Đơn giá (đ)"), ("thanh_tien", "Thành tiền (đ)"), ("warning", "So với cùng NCC")]

    def __init__(self, parent, ctrl, receipt):
        super().__init__(parent)
        self.ctrl, self.receipt = ctrl, receipt
        self.setWindowTitle(f"Phiếu nhập #{receipt}")
        self.resize(850, 490)
        layout = QVBoxLayout(self)
        self.info = QLabel()
        self.info.setTextFormat(0)
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        self.table = DataTable(self.COLUMNS, numeric=True)
        layout.addWidget(self.table, 1)
        row = QHBoxLayout()
        button("In phiếu", self.print_receipt, row)
        if ctrl.allowed(V.CHU_GARAGE):
            self.pay = button("Ghi nhận thanh toán", self.payment, row)
            self.cancel = button("Hủy phiếu", self.cancel_receipt, row)
        row.addStretch(1)
        button("Đóng", self.accept, row)
        layout.addLayout(row)
        self.refresh()

    def refresh(self):
        self.header, self.lines = self.ctrl.purchase_detail(self.receipt)
        h = self.header
        for row in self.lines:
            row["warning"] = price_change(row["gia_truoc"], row["don_gia_nhap"])
        self.table.fill(self.lines)
        self.info.setText(f"{h['ten_ncc']} · {display(h['ngay_nhap'])} · {h['ho_ten']}\n"
                          f"Tổng {display(h['tong_tien_nhap'])} đ · {purchase_status(h)}"
                          + (f" · Còn {display(h['con_no'])} đ" if h["con_no"] is not None and not h["huy_luc"] else "")
                          + (f"\n{h['ly_do_huy']}" if h["huy_luc"] else "")
                          + (f"\nGhi chú: {h['ghi_chu']}" if h["ghi_chu"] else ""))
        if hasattr(self, "pay"):
            self.pay.setEnabled(not h["huy_luc"] and (h["con_no"] is None or h["con_no"] > 0))
            self.cancel.setEnabled(not h["huy_luc"] and h["da_thanh_toan"] == 0)

    def print_receipt(self):
        print_preview(self, self.windowTitle(), escape(self.info.text()).replace("\n", "<br>") + table_html(self.COLUMNS, self.lines))

    def payment(self):
        form = FormDialog(self, "Ghi nhận thanh toán nhà cung cấp", [("paid", "Tổng đã trả đến nay (đ)", "money", True)],
                          lambda d: self.ctrl.update_purchase_payment(self.receipt, d["paid"]),
                          {"paid": self.header["da_thanh_toan"] or 0})
        if form.exec_() == QDialog.Accepted:
            self.refresh()

    def cancel_receipt(self):
        form = FormDialog(self, "Hủy phiếu nhập và đảo tồn kho", [("note", "Lý do hủy", "memo", True)],
                          lambda d: self.ctrl.cancel_purchase(self.receipt, d["note"]))
        if form.exec_() == QDialog.Accepted:
            self.refresh()
