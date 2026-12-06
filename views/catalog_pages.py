from datetime import date

from PyQt5.QtCore import QDate, Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (QComboBox, QDateEdit, QDialog, QFileDialog, QGridLayout, QGroupBox, QHeaderView,
    QHBoxLayout, QLabel, QMenu, QMessageBox, QPushButton, QTabWidget, QVBoxLayout, QWidget)

from models.danh_muc import CATALOGS, PART_UNITS, PRIORITIES
from models.trang_thai import VaiTro as V
from views.widgets import CenteredDialog, DataTable, FormDialog, button, display, run, toolbar
from views.stock_dialogs import PurchaseDetailDialog, PurchaseDialog, purchase_status
from views.customer_detail_dialog import CustomerDetailDialog


# Placeholder tìm kiếm mặc định theo catalog
_SEARCH_PLACEHOLDERS = {
    "khach_hang": "Tìm tên, số điện thoại, địa chỉ… (gõ để lọc)",
    "xe": "Tìm biển số, chủ xe, hãng, dòng xe… (gõ để lọc)",
    "hang_xe": "Tìm tên hãng, xuất xứ… (gõ để lọc)",
    "dich_vu": "Tìm tên dịch vụ… (gõ để lọc)",
    "phu_tung": "Tìm tên phụ tùng, đơn vị tính… (gõ để lọc)",
    "nha_cung_cap": "Tìm tên nhà cung cấp, số điện thoại… (gõ để lọc)",
}

RECEIPT_COLUMNS = [("ma_phieu_nhap", "Phiếu nhập"), ("ngay_nhap", "Ngày nhập"), ("ten_ncc", "Nhà cung cấp"),
                   ("mat_hang", "Phụ tùng"), ("so_dong", "Số dòng"), ("tong_tien_nhap", "Tổng phiếu (đ)"),
                   ("payment_status", "Thanh toán")]


def purchase_rows(rows):
    return [{**row, "payment_status": purchase_status(row)} for row in rows]


class CatalogPage(QWidget):
    @staticmethod
    def low_stock(row):
        return row["dang_hoat_dong"] and row["so_luong_ton"] < row["muc_ton_toi_thieu"]

    def __init__(self, ctrl, name, open_repair=None):
        super().__init__()
        self.ctrl, self.name, self.spec = ctrl, name, CATALOGS[name]
        self.open_repair = open_repair
        layout = QVBoxLayout(self)

        placeholder = _SEARCH_PLACEHOLDERS.get(name, "Tìm kiếm… (gõ để lọc)")
        row, search = toolbar(layout, placeholder)

        reload = button("⟳" if name == "phu_tung" else "Tải lại", self.refresh, row)
        reload.setToolTip("Tải lại")
        roles = (V.TIEP_NHAN,) if name in ("khach_hang", "xe", "hang_xe") else (V.NHAN_VIEN_KHO,) if name in ("phu_tung", "nha_cung_cap") else (V.CHU_GARAGE,)
        self.editable = ctrl.allowed(*roles)

        if self.editable:
            button("Thêm mới", lambda: self.edit(), row, True)
            self.edit_btn = button("Chỉnh sửa", lambda: self.edit(self.table.selected()), row)
            self.edit_btn.setEnabled(False)

        # Nút xem hồ sơ khách hàng
        if name == "khach_hang":
            self.detail_btn = button("Xem hồ sơ", self.open_customer_detail, row)
            self.detail_btn.setEnabled(False)
            if ctrl.allowed(V.CHU_GARAGE):
                button("Gộp khách trùng", self.merge_customer, row)
        if name == "nha_cung_cap":
            self.detail_btn = button("Xem chi tiết", self.open_supplier, row)
            self.detail_btn.setEnabled(False)

        # Nút tiếp nhận xe nhanh trên tab Xe
        if name == "xe" and open_repair and ctrl.allowed(V.TIEP_NHAN):
            self.receive_btn = button("Tiếp nhận xe", self.receive_selected_vehicle, row, True)
            self.receive_btn.setEnabled(False)

        # Nút Ngừng hoạt động (soft-delete) nếu bảng có cột dang_hoat_dong
        if self.editable and any(k == "dang_hoat_dong" for k, _, _, _ in self.spec["fields"]):
            if name == "phu_tung":
                self.actions_btn = QPushButton("Thao tác")
                self.actions_btn.setEnabled(False)
                menu = QMenu(self.actions_btn)
                if ctrl.allowed(V.CHU_GARAGE):
                    menu.addAction("Kiểm kê / điều chỉnh", lambda: run(self, self.stock_count))
                menu.addAction("Đổi trạng thái hoạt động", lambda: run(self, self.toggle_active))
                self.actions_btn.setMenu(menu)
                row.addWidget(self.actions_btn)
            else:
                self.toggle_active_btn = button("Ngừng HĐ", self.toggle_active, row)
                self.toggle_active_btn.setEnabled(False)

        # Nút xuất Excel
        if name == "xe" and ctrl.allowed(V.CHU_GARAGE):
            more_button = QPushButton("Thao tác")
            menu = QMenu(more_button)
            self.plate_btn = menu.addAction("Đổi biển số", lambda: run(self,self.change_plate))
            self.plate_btn.setEnabled(False)
            menu.addAction("Xuất Excel", self.export_excel)
            more_button.setMenu(menu)
            row.addWidget(more_button)
        elif name != "xe" and (name != "khach_hang" or ctrl.allowed(V.CHU_GARAGE)):
            button("Xuất Excel", self.export_excel, row)

        # Xây dựng danh sách cột
        columns = []
        if name == "hang_xe":
            columns += [(k + "_label" if kind in ("khach_hang", "hang_xe") else k, label)
                        for k, label, kind, _ in self.spec["fields"] if k != self.spec["key"]]
            columns += [("so_xe", "Số xe quản lý")]
            columns += self.spec.get("extra", [])
        elif name == "xe":
            columns = [("bien_so", "Biển số"), ("chu_xe", "Chủ xe"), ("so_dien_thoai", "SĐT chủ xe"),
                       ("ten_hang_xe", "Hãng xe"), ("xuong_label", "Vị trí xe")]
            columns += [(k, label) for k, label, _, _ in self.spec["fields"] if k not in {"bien_so", "ma_kh", "ma_hang_xe"}]
        elif name == "khach_hang":
            columns += [("ma_kh_hien_thi", "Mã KH")]
            columns += [(k + "_label" if kind in ("khach_hang", "hang_xe") else k, label)
                        for k, label, kind, _ in self.spec["fields"] if k != self.spec["key"]]
            columns += [("so_xe", "Số xe"), ("so_con_no", "Công nợ (đ)"), ("debt_label", "Tình trạng nợ"), ("lan_sua_cuoi", "Lần vào xưởng gần nhất")]
            columns += self.spec.get("extra", [])
        else:
            columns += [(k + "_label" if kind in ("khach_hang", "hang_xe") else k, label)
                        for k, label, kind, _ in self.spec["fields"] if k != self.spec["key"]]
            columns += self.spec.get("extra", [])

        if name == "phu_tung":
            order = ("ten_phu_tung", "don_vi_tinh", "so_luong_ton", "muc_ton_toi_thieu", "don_gia_ban_hien_tai",
                     "don_gia_nhap_gan_nhat", "gia_von_binh_quan", "moc_gia_von_luc", "dang_hoat_dong")
            labels = dict(columns)
            columns = [(key, labels[key]) for key in order]
            self.table = DataTable(columns, stretch_col=0, numeric=True, sort_key="ten_phu_tung")
        elif name == "nha_cung_cap":
            keys = dict(columns)
            columns = [(key, keys[key]) for key in ("ten_ncc", "so_dien_thoai", "dia_chi")]
            columns += [("tong_nhap", "Tổng đã nhập (đ)"), ("con_no", "Nợ đã đối chiếu (đ)"), ("dang_hoat_dong", "Hoạt động")]
            self.table = DataTable(columns, stretch_col=2, numeric=True, sort_key="ten_ncc")
        elif name == "xe":
            self.table = DataTable(columns, stretch_col=1, sort_key="bien_so")
            self.table.setWordWrap(False)
        elif name == "khach_hang":
            self.table = DataTable(columns, numeric=True)
        else:
            self.table = DataTable(columns)
        search.textChanged.connect(self.table.filter)

        # Bộ lọc trạng thái cho hang_xe
        if name == "hang_xe":
            self._add_status_filter(row)
        elif name == "xe":
            filter_row = QHBoxLayout()
            self._add_xe_filters(filter_row)
            filter_row.addStretch()
            layout.addLayout(filter_row)
        elif name == "phu_tung":
            self.stock_filter = QComboBox()
            self.stock_filter.addItems(["Mọi mức tồn", "Sắp hết hàng"])
            row.addWidget(self.stock_filter)
            self.table.extra_row_visible = lambda item: not self.stock_filter.currentIndex() or self.low_stock(item)
            self.stock_filter.currentIndexChanged.connect(lambda: self.table.filter(self.table.query))

        if self.editable:
            self.table.doubleClicked.connect(lambda _: self.open_selected())
            self.table.itemSelectionChanged.connect(self._on_selection_changed)

        layout.addWidget(self.table)
        self.note = QLabel()
        self.note.setProperty("muted", True)
        layout.addWidget(self.note)

    def _add_status_filter(self, row):
        """Bộ lọc Đang hoạt động / Ngừng cho hang_xe."""
        self._status_filter = QComboBox()
        self._status_filter.addItem("Tất cả", None)
        self._status_filter.addItem("● Hoạt động", True)
        self._status_filter.addItem("○ Ngừng", False)
        self._status_filter.setFixedWidth(130)
        self._status_filter.currentIndexChanged.connect(
            lambda: self.table.filter(self.table.query)
        )
        row.addWidget(self._status_filter)
        self.table.extra_row_visible = self._row_status_visible

    def _row_status_visible(self, row_data: dict) -> bool:
        if not hasattr(self, "_status_filter"):
            return True
        val = self._status_filter.currentData()
        if val is None:
            return True
        return row_data.get("dang_hoat_dong", True) == val

    def _add_xe_filters(self, row):
        """Bộ lọc hãng xe và năm sản xuất trên tab Xe."""
        self._hang_filter = QComboBox()
        self._hang_filter.addItem("Tất cả hãng xe", None)
        try:
            for h in self.ctrl.options("hang_xe"):
                self._hang_filter.addItem(h["label"], h["id"])
        except Exception:
            pass
        self._hang_filter.currentIndexChanged.connect(lambda: self.table.filter(self.table.query))
        row.addWidget(self._hang_filter)
        self.expiry_filter = QComboBox()
        self.expiry_filter.addItems(["Mọi hạn", "Đến hạn trong 30 ngày", "Đã quá hạn"])
        self.expiry_filter.currentIndexChanged.connect(lambda: self.table.filter(self.table.query))
        row.addWidget(self.expiry_filter)
        self.table.extra_row_visible = self._row_xe_filter_visible

    def _row_xe_filter_visible(self, row_data: dict) -> bool:
        if not hasattr(self, "_hang_filter"):
            return True
        hid = self._hang_filter.currentData()
        if hid is not None and row_data.get("ma_hang_xe") != hid:
            return False
        status = self.expiry_filter.currentIndex()
        days = [(row_data[key]-self.catalog_day).days for key in ("han_dang_kiem","han_bao_hiem") if row_data.get(key)]
        if status == 1:
            return any(0 <= value <= 30 for value in days)
        if status == 2:
            return any(value < 0 for value in days)
        return True

    def _on_selection_changed(self):
        has_sel = (self.table.currentRow() >= 0
                   and not self.table.isRowHidden(self.table.currentRow()))
        if self.editable and hasattr(self, "edit_btn"):
            self.edit_btn.setEnabled(has_sel)
        if hasattr(self, "detail_btn"):
            self.detail_btn.setEnabled(has_sel)
        if hasattr(self, "receive_btn"):
            in_shop = has_sel and self.table.selected()["trong_xuong"]
            self.receive_btn.setEnabled(has_sel and not in_shop)
            self.receive_btn.setToolTip("Xe đang có phiếu mở trong xưởng." if in_shop else "")
        if hasattr(self, "plate_btn"):
            self.plate_btn.setEnabled(has_sel)
        if hasattr(self, "toggle_active_btn"):
            self.toggle_active_btn.setEnabled(has_sel)
        if hasattr(self, "actions_btn"):
            self.actions_btn.setEnabled(has_sel)

    def open_selected(self):
        from views.widgets import run
        if self.name == "khach_hang":
            run(self, self.open_customer_detail)
        elif self.name == "nha_cung_cap":
            run(self, self.open_supplier)
        else:
            run(self, lambda: self.edit(self.table.selected()))

    def open_customer_detail(self):
        try:
            row = self.table.selected()
            dlg = CustomerDetailDialog(self, self.ctrl, row, on_receive_car=self._receive_car_from_detail if self.open_repair else None)
            dlg.exec_()
        except Exception as exc:
            from views.widgets import show_error
            show_error(self, exc)

    def _receive_car_from_detail(self, bien_so):
        from views.repair_pages import _ReceiveDialog
        dialog = _ReceiveDialog(self, self.ctrl)
        idx = dialog.plate_combo.findData(bien_so)
        if idx >= 0:
            dialog.plate_combo.setCurrentIndex(idx)
        if dialog.exec_() == QDialog.Accepted and dialog.result_order_id:
            self.open_repair(dialog.result_order_id)

    def receive_selected_vehicle(self):
        try:
            row = self.table.selected()
            self._receive_car_from_detail(row["bien_so"])
        except Exception as exc:
            from views.widgets import show_error
            show_error(self, exc)

    def toggle_active(self):
        try:
            row = self.table.selected()
            cur_active = row.get("dang_hoat_dong", True)
            action_text = "ngừng hoạt động" if cur_active else "kích hoạt lại"
            name_val = row.get("ten_hang_xe") or row.get("ten_dich_vu") or row.get("ten_phu_tung") or row.get("ten_ncc") or ""
            ret = QMessageBox.question(
                self, "Xác nhận",
                f"Bạn có chắc muốn {action_text} mục '{name_val}'?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            if ret == QMessageBox.Yes:
                self.ctrl.save_catalog(self.name, {**row, "dang_hoat_dong": not cur_active}, row[self.spec["key"]])
                self.refresh()
        except Exception as exc:
            from views.widgets import show_error
            show_error(self, exc)

    def change_plate(self):
        row = self.table.selected()
        plate = row["bien_so"]
        form = FormDialog(self, f"Đổi biển số {plate}", [("new", "Biển số mới", "text", True),
                          ("reason", "Lý do", "memo", True)],
                          lambda d: self.ctrl.change_plate(plate, d["new"], d["reason"]))
        if form.exec_() == QDialog.Accepted:
            self.refresh()

    def merge_customer(self):
        source = self.table.selected()
        choices = [item for item in self.ctrl.options("khach_hang") if item["id"] != source["ma_kh"]]
        form = FormDialog(self, f"Gộp hồ sơ {source['ho_ten']} vào khách khác", [
            ("target", "Hồ sơ giữ lại", "target", True), ("note", "Lý do gộp", "memo", True)],
            lambda d: self.ctrl.merge_customer(source["ma_kh"],d["target"],d["note"]), options={"target":choices})
        if form.exec_() == QDialog.Accepted:
            self.refresh()

    def export_excel(self):
        try:
            sensitive = self.name in ("khach_hang", "xe")
            if sensitive:
                self.ctrl.check(V.CHU_GARAGE)
            path, _ = QFileDialog.getSaveFileName(self, "Xuất danh sách ra Excel", f"Danh_sach_{self.name}.xlsx", "Excel Files (*.xlsx)")
            if not path:
                return
            from openpyxl import Workbook
            wb = Workbook()
            ws = wb.active
            ws.title = self.spec["title"]
            columns = [label for _, label in self.table.columns]
            ws.append(columns)
            count = 0
            for r in range(self.table.rowCount()):
                if not self.table.isRowHidden(r):
                    ws.append([self.table.item(r, c).text() if self.table.item(r, c) else "" for c in range(self.table.columnCount())])
                    count += 1
            if sensitive:
                self.ctrl.log_export(self.name, count)
            wb.save(path)
            QMessageBox.information(self, "Xuất Excel thành công", f"Đã xuất {count} dòng ra tệp:\n{path}")
        except Exception as exc:
            from views.widgets import show_error
            show_error(self, exc)

    def refresh(self):
        rows = self.ctrl.catalog(self.name)

        # Tạo label cho khách hàng và hãng xe
        for relation in ("khach_hang", "hang_xe"):
            if any(kind == relation for _, _, kind, _ in self.spec["fields"]):
                labels = {r["id"]: r["label"] for r in self.ctrl.options(relation)}
                for row in rows:
                    key = "ma_kh" if relation == "khach_hang" else "ma_hang_xe"
                    row[key + "_label"] = labels.get(row[key], str(row[key]))

        # Thêm mã khách hàng hiển thị KH0001 và thông tin số xe, công nợ, lần sửa cuối
        if self.name == "khach_hang":
            xe_rows = self.ctrl.catalog("xe")
            xe_count = {}
            for xe in xe_rows:
                cid = xe.get("ma_kh")
                xe_count[cid] = xe_count.get(cid, 0) + 1

            invoices = []
            try:
                invoices = self.ctrl.invoices()
            except Exception:
                pass
            debt_map = {}
            for inv in invoices:
                cid = inv.get("ma_kh")
                debt_map[cid] = debt_map.get(cid, 0) + (inv.get("so_con_no") or 0)

            orders = []
            try:
                orders = self.ctrl.orders()
            except Exception:
                pass
            last_visit = {}
            for o in orders:
                cid = o.get("ma_kh")
                if cid and cid not in last_visit:
                    last_visit[cid] = display(o.get("ngay_tiep_nhan"))

            for row in rows:
                pk = row.get("ma_kh") or 0
                row["ma_kh_hien_thi"] = f"KH{int(pk):04d}"
                row["so_xe"] = xe_count.get(pk, 0)
                debt = debt_map.get(pk, 0)
                row["so_con_no"] = debt
                row["debt_label"] = "Còn nợ" if debt else "—"
                row["lan_sua_cuoi"] = last_visit.get(pk, "—")

        # Thêm số xe đang quản lý cho hang_xe
        if self.name == "hang_xe":
            xe_rows = self.ctrl.catalog("xe")
            count_map = {}
            for xe in xe_rows:
                hid = xe.get("ma_hang_xe")
                count_map[hid] = count_map.get(hid, 0) + 1
            for row in rows:
                row["so_xe"] = count_map.get(row["ma_hang_xe"], 0)

        if self.name == "xe":
            self.catalog_day = self.ctrl.repair_clock().date()
            for row in rows:
                row["xuong_label"] = "Đang trong xưởng" if row["trong_xuong"] else "—"
        self.table.fill(rows)
        if self.name == "xe":
            serial = next(i for i,(key,_) in enumerate(self.table.columns) if key == "so_may")
            self.table.setColumnWidth(serial, 100)
        if self.name in ("xe", "khach_hang"):
            marker = "xuong_label" if self.name == "xe" else "debt_label"
            column = next(i for i,(key,_) in enumerate(self.table.columns) if key == marker)
            for i in range(self.table.rowCount()):
                cell = self.table.item(i,column)
                if cell.text() != "—":
                    cell.setBackground(QColor("#FFF2E2"))
                    cell.setForeground(QColor("#8C4A13"))
        note = f"{len(rows)} bản ghi"
        if self.name == "phu_tung":
            self.stock_highlights(rows)
            note += f" · {sum(self.low_stock(r) for r in rows)} phụ tùng dưới mức tối thiểu"
            if any(r["gia_von_binh_quan"] is None and r["so_luong_ton"] for r in rows):
                note += " · Tồn cũ chưa có giá vốn cần xác nhận khi kiểm kê."
        elif self.name == "nha_cung_cap":
            unknown = sum(r["chua_doi_chieu"] for r in rows)
            if unknown:
                note += f" · {unknown} phiếu cũ chưa đối chiếu thanh toán"
        self.note.setText(note)

    def stock_highlights(self, rows):
        columns = {key: i for i, (key, _) in enumerate(self.table.columns)}
        for field in ("gia_von_binh_quan", "moc_gia_von_luc"):
            self.table.setColumnHidden(columns[field], not any(r[field] is not None for r in rows))
        for index in range(self.table.rowCount()):
            row = self.table.item(index, 0).data(Qt.UserRole)
            if self.low_stock(row):
                for column in range(self.table.columnCount()):
                    self.table.item(index, column).setBackground(QColor("#FFF2E2"))
                self.table.item(index, columns["so_luong_ton"]).setToolTip("Tồn kho dưới mức tối thiểu")
            if row["don_gia_ban_hien_tai"] < row["don_gia_nhap_gan_nhat"]:
                cell = self.table.item(index, columns["don_gia_ban_hien_tai"])
                cell.setBackground(QColor("#FEE2E2"))
                cell.setForeground(QColor("#991B1B"))
                cell.setToolTip("Giá bán thấp hơn giá nhập gần nhất")

    def edit(self, row=None):
        options = {kind: self.ctrl.options(kind) for _, _, kind, _ in self.spec["fields"] if kind in ("khach_hang", "hang_xe")}
        if self.name == "phu_tung":
            options["part_unit"] = [{"id": unit, "label": unit} for unit in PART_UNITS]
        dialog = FormDialog(self, ("Chỉnh sửa " if row else "Thêm ") + self.spec["title"].lower(),
            self.spec["fields"], lambda data: self.ctrl.save_catalog(self.name, {**data, "_original": row}, row[self.spec["key"]] if row else None),
            values=row, options=options)
        if dialog.exec_() == QDialog.Accepted:
            self.refresh()

    def stock_count(self, row=None):
        row = row or self.table.selected()
        fields = [("qty", "Tồn thực tế", "int", True), ("note", "Lý do điều chỉnh", "memo", True)]
        if row["gia_von_binh_quan"] is None:
            fields += [("set_cost", "Xác nhận có chứng từ giá vốn của lượng tồn", "bool", False),
                       ("cost", "Giá vốn một đơn vị (đ)", "money", False)]
        dialog = FormDialog(self, f"Kiểm kê {row['ten_phu_tung']} · Tồn sổ {display(row['so_luong_ton'])}",
            fields, lambda d: self.ctrl.stock_count(row["ma_phu_tung"], row["so_luong_ton"],
                d["qty"], d["note"], d.get("cost") if d.get("set_cost") else None),
            {"qty": row["so_luong_ton"], "set_cost": False})
        if dialog.exec_() == QDialog.Accepted:
            self.refresh()
            return True
        return False

    def open_supplier(self):
        supplier = self.table.selected()
        dial = CenteredDialog(self)
        dial.setWindowTitle(supplier["ten_ncc"])
        dial.resize(850, 540)
        layout = QVBoxLayout(dial)
        info = QLabel()
        info.setTextFormat(Qt.PlainText)
        info.setWordWrap(True)
        layout.addWidget(info)
        table = DataTable(RECEIPT_COLUMNS, stretch_col=3, numeric=True)
        layout.addWidget(table)

        def refresh():
            supplier_id = supplier["ma_ncc"]
            current = next(row for row in self.ctrl.catalog("nha_cung_cap") if row["ma_ncc"] == supplier_id)
            rows = purchase_rows(self.ctrl.purchase_summary(supplier_id))
            info.setText(f"{current['so_dien_thoai']} · {current['dia_chi'] or 'Chưa có địa chỉ'}\n"
                         f"Liên hệ {display(current['nguoi_lien_he'])} · MST {display(current['ma_so_thue'])}\n"
                         f"Điều khoản {display(current['dieu_khoan_thanh_toan'])}\n"
                         f"Tổng đã nhập {display(current['tong_nhap'])} đ · Nợ đã đối chiếu {display(current['con_no'])} đ"
                         f" · {current['chua_doi_chieu']} phiếu chưa đối chiếu")
            table.fill(rows)

        def open_receipt():
            PurchaseDetailDialog(dial, self.ctrl, table.selected()["ma_phieu_nhap"]).exec_()
            refresh()

        table.doubleClicked.connect(lambda _: run(dial, open_receipt))
        row = QHBoxLayout()
        button("Xem phiếu", open_receipt, row)
        button("Đóng", dial.accept, row)
        layout.addLayout(row)
        refresh()
        dial.exec_()
        self.refresh()


class CatalogTabs(QTabWidget):
    def __init__(self, ctrl, names, open_repair=None):
        super().__init__()
        for name in names:
            self.addTab(CatalogPage(ctrl, name, open_repair), CATALOGS[name]["title"])
        if open_repair and "xe" in names:
            lookup = QWidget()
            box = QVBoxLayout(lookup)
            actions, search = toolbar(box, "Tìm biển số, SĐT hoặc tên khách…")
            table = DataTable([("bien_so", "Biển số"), ("chu_xe", "Chủ xe"), ("so_dien_thoai", "Điện thoại"),
                               ("ten_hang_xe", "Hãng"), ("doi_xe", "Dòng xe"), ("xuong_label", "Vị trí xe")], stretch_col=1)
            box.addWidget(table, 1)
            car_page = self.widget(names.index("xe"))
            def receive_selected():
                vehicle = table.selected()
                if not vehicle["trong_xuong"]:
                    car_page._receive_car_from_detail(vehicle["bien_so"])
            receive = button("Tiếp nhận", receive_selected, actions, True)
            receive.setEnabled(False)
            def enable_receive():
                items = table.selectedItems()
                available = items and not table.isRowHidden(items[0].row()) and not table.item(items[0].row(),0).data(Qt.UserRole)["trong_xuong"]
                receive.setEnabled(bool(available))
            def refresh_lookup():
                table.fill([{**r,"xuong_label":"Đang trong xưởng" if r["trong_xuong"] else "—"} for r in ctrl.catalog("xe")])
                enable_receive()
            def filter_lookup(value):
                table.filter(value)
                enable_receive()
            table.itemSelectionChanged.connect(enable_receive)
            search.textChanged.connect(filter_lookup)
            lookup.refresh = refresh_lookup
            self.insertTab(0, lookup, "Tìm xe nhanh")
        self.currentChanged.connect(lambda _: self.reload())

    def reload(self):
        from views.widgets import run
        run(self, self.refresh)

    def refresh(self):
        self.currentWidget().refresh()


class InventoryPage(QTabWidget):
    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        self.parts = CatalogPage(ctrl, "phu_tung")
        self.addTab(self.parts, "Phụ tùng && tồn kho")
        self.addTab(CatalogPage(ctrl, "nha_cung_cap"), "Nhà cung cấp")
        purchases = QWidget()
        layout = QVBoxLayout(purchases)
        row, search = toolbar(layout, "Tìm phiếu nhập, phụ tùng, nhà cung cấp…")
        button("Nhập phụ tùng", self.purchase, row, True)
        button("Xem chi tiết", self.open_receipt, row)
        button("Tải lại", self.refresh, row)
        banner = QLabel("Để xuất hoặc hoàn trả phụ tùng, mở phiếu trong mục Sửa chữa & xuất kho.")
        banner.setProperty("muted", True)
        banner.setWordWrap(True)
        layout.addWidget(banner)
        self.receipts = DataTable(RECEIPT_COLUMNS, stretch_col=3, numeric=True)
        self.receipts.horizontalHeader().setSortIndicator(0, Qt.DescendingOrder)
        self.receipts.doubleClicked.connect(lambda _: run(self, self.open_receipt))
        search.textChanged.connect(self.receipts.filter)
        layout.addWidget(self.receipts)
        self.addTab(purchases, "Nhập kho")
        self.movements = self.history_tab("Biến động kho", [("ma_bien_dong", "Mã"), ("thoi_diem", "Thời điểm"),
            ("ten_phu_tung", "Phụ tùng"), ("loai", "Loại"), ("ma_tham_chieu", "Mã chứng từ chi tiết"),
            ("ton_truoc", "Tồn trước"), ("ton_sau", "Tồn sau"), ("chenh_lech", "Chênh lệch"), ("ho_ten", "Người ghi nhận")])
        self.counts = self.history_tab("Kiểm kê", [("ma_kiem_ke", "Mã kiểm kê"), ("duyet_luc", "Thời điểm"),
            ("ten_phu_tung", "Phụ tùng"), ("ton_truoc", "Tồn trước"), ("ton_thuc_te", "Tồn thực tế"),
            ("chenh_lech", "Chênh lệch"), ("ly_do", "Lý do"), ("ho_ten", "Người duyệt"),
            ("gia_von_xac_nhan", "Giá vốn xác nhận")], "Tìm theo phụ tùng, mã kiểm kê, người duyệt…",
            "Chưa có lần kiểm kê nào. Dùng Tạo phiên kiểm kê để ghi nhận tồn thực tế.",
            [("Tạo phiên kiểm kê", self.count_stock)] if ctrl.allowed(V.CHU_GARAGE) else [], stretch=6)
        self.requests = self.history_tab("Yêu cầu phụ tùng", [("ma_yeu_cau", "Yêu cầu"), ("ma_psc", "Phiếu sửa"),
            ("bien_so", "Biển số"), ("ten_phu_tung", "Phụ tùng"), ("con_can", "Cần xuất"),
            ("so_luong_ton", "Tồn hiện tại"), ("hang_ve_du_kien", "Dự kiến hàng về"),
            ("ten_ncc", "NCC dự kiến"), ("stock_status", "Tình trạng"), ("delivery_warning", "Hẹn giao"),
            ("phieu_nhap", "Phiếu nhập")],
            "Tìm theo phiếu sửa, biển số, phụ tùng…",
            "Chưa có yêu cầu phụ tùng. Chọn Chờ phụ tùng trên phiếu sửa khi hàng trong kho không đủ.",
            [("Tạo phiếu nhập", self.purchase_from_request), ("Đã đặt", self.order_request),
             ("Đã có hàng", self.mark_request_ready), ("Hủy yêu cầu", self.cancel_request)], stretch=3)
        self.setUsesScrollButtons(True)
        self.currentChanged.connect(lambda _: self.reload())

    def history_tab(self, title, columns, placeholder="Tìm theo phụ tùng, mã hoặc người ghi nhận…",
                    empty="Chưa có biến động kho.", actions=(), stretch=None):
        page = QWidget()
        layout = QVBoxLayout(page)
        row, search = toolbar(layout, placeholder)
        if actions:
            (label, action), *more = actions
            button(label, action, row, True)
            if more:
                actions_button = QPushButton("Thao tác")
                menu = QMenu(actions_button)
                for label, action in more:
                    menu.addAction(label, lambda checked=False, callback=action: run(self, callback))
                actions_button.setMenu(menu)
                row.addWidget(actions_button)
        button("Tải lại", self.refresh, row)
        table = DataTable(columns, stretch_col=stretch, numeric=True)
        table.horizontalHeader().setSortIndicator(0, Qt.DescendingOrder)
        search.textChanged.connect(table.filter)
        layout.addWidget(table)
        table.empty_message = QLabel(empty)
        table.empty_message.setWordWrap(True)
        table.empty_message.setAlignment(Qt.AlignCenter)
        layout.addWidget(table.empty_message, 1)
        self.addTab(page, title)
        return table

    def reload(self):
        from views.widgets import run
        run(self, self.refresh)

    def refresh(self):
        if self.currentIndex() == 2:
            self.receipts.fill(purchase_rows(self.ctrl.purchase_summary()))
        elif self.currentIndex() in (3, 4):
            movements, counts = self.ctrl.stock_history()
            self.fill_history(self.movements, movements)
            self.fill_history(self.counts, counts)
        elif self.currentIndex() == 5:
            rows = [{**r, "delivery_warning": "Về trễ" if r["ve_tre"] and not r["ket_thuc_luc"] else "—"}
                    for r in self.ctrl.parts_requests()]
            self.fill_history(self.requests, rows)
            tones = {"Chờ đặt": "#8C4A13", "Đã đặt": "#1D4E89", "Hàng đã về": "#12623B", "Đã xuất": "#12623B"}
            for i in range(self.requests.rowCount()):
                status = self.requests.item(i, 8)
                status.setForeground(QColor(tones.get(status.text(), "#586973")))
                if status.text() in tones:
                    status.setBackground(QColor({"Chờ đặt": "#FFF2E2", "Đã đặt": "#E8F1FF"}.get(status.text(), "#EAF8ED")))
                request = self.requests.item(i, 0).data(Qt.UserRole)
                if request["ly_do_huy"]:
                    status.setToolTip(request["ly_do_huy"])
                if self.requests.item(i, 9).text() == "Về trễ":
                    self.requests.item(i, 9).setForeground(QColor("#991B1B"))
                    self.requests.item(i, 9).setToolTip(f"Hẹn giao {display(request['hen_hieu_luc'])}")
        else:
            self.currentWidget().refresh()

    @staticmethod
    def fill_history(table, rows):
        table.fill(rows)
        header = table.horizontalHeader()
        for index, (key, _) in enumerate(table.columns):
            if key in {"ten_phu_tung", "ma_kiem_ke", "ma_yeu_cau", "ma_psc", "con_can", "ton_truoc", "ton_thuc_te", "chenh_lech", "so_luong_ton"}:
                header.setSectionResizeMode(index, QHeaderView.Interactive)
                table.setColumnWidth(index, min(175 if key == "ten_phu_tung" else 116, table.columnWidth(index)))
        table.setVisible(bool(rows))
        table.empty_message.setVisible(not rows)

    def open_receipt(self):
        PurchaseDetailDialog(self, self.ctrl, self.receipts.selected()["ma_phieu_nhap"]).exec_()
        self.refresh()

    def count_stock(self):
        parts = {r["ma_phu_tung"]: r for r in self.ctrl.catalog("phu_tung")}
        options = [{"id": key, "label": value["ten_phu_tung"]} for key, value in parts.items()]
        form = FormDialog(self, "Tạo phiên kiểm kê", [("part", "Phụ tùng", "parts", True)],
                          lambda d: d["part"], options={"parts": options})
        if form.exec_() == QDialog.Accepted and self.parts.stock_count(parts[form.result_value]):
            self.refresh()

    def purchase_from_request(self):
        request = self.requests.selected()
        rows = [r for r in self.ctrl.parts_requests() if r["ma_yeu_cau"] == request["ma_yeu_cau"]
                and not r["ket_thuc_luc"] and r["can_nhap"] > 0]
        if not rows:
            QMessageBox.information(self, "Yêu cầu phụ tùng", "Yêu cầu đã kết thúc hoặc tồn kho đã đủ.")
            return
        self.purchase(rows)

    def order_request(self):
        request = self.requests.selected()
        form = FormDialog(self, "Đặt phụ tùng", [("supplier", "Nhà cung cấp", "supplier", True)],
                          lambda d: self.ctrl.update_parts_request(request["ma_yeu_cau"], "order", d["supplier"]),
                          {"supplier": request["ma_ncc_du_kien"]}, {"supplier": self.ctrl.options("nha_cung_cap")})
        if form.exec_() == QDialog.Accepted:
            self.refresh()

    def mark_request_ready(self):
        self.ctrl.update_parts_request(self.requests.selected()["ma_yeu_cau"], "ready")
        self.refresh()
        QMessageBox.information(self, "Yêu cầu phụ tùng", "Đã xác nhận đủ hàng. Mở phiếu sửa để tiếp tục sửa chữa.")

    def cancel_request(self):
        request = self.requests.selected()
        form = FormDialog(self, "Hủy yêu cầu phụ tùng", [("reason", "Lý do hủy", "memo", True)],
                          lambda d: self.ctrl.update_parts_request(request["ma_yeu_cau"], "cancel", reason=d["reason"]))
        if form.exec_() == QDialog.Accepted:
            self.refresh()

    def purchase(self, request_rows=()):
        before = {r["ma_yeu_cau"] for r in self.ctrl.pending_parts() if r["con_thieu"]}
        if PurchaseDialog(self, self.ctrl, request_rows).exec_() == QDialog.Accepted:
            self.refresh()
            ready = {r["ma_psc"] for r in self.ctrl.pending_parts() if r["ma_yeu_cau"] in before and not r["con_thieu"]}
            if ready:
                from PyQt5.QtWidgets import QMessageBox
                QMessageBox.information(self, "Phụ tùng đã về",
                    "Đã có đủ tồn kho cho phiếu " + ", ".join(f"#{n}" for n in sorted(ready))
                    + ". Xem tab Yêu cầu phụ tùng để đối chiếu.")


class UsersPage(QWidget):
    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        layout = QVBoxLayout(self)
        row, search = toolbar(layout, "Tìm tên nhân viên, tài khoản, vai trò…")
        button("Thêm nhân viên", lambda: self.edit(), row, True)
        self.edit_btn = button("Chỉnh sửa / đổi mật khẩu", lambda: self.edit(self.table.selected()), row)
        self.edit_btn.setEnabled(False)
        button("Tải lại", self.refresh, row)
        self.table = DataTable([("ma_nv", "Mã NV"), ("ho_ten", "Họ tên"), ("so_dien_thoai", "Điện thoại"),
            ("ten_dang_nhap", "Tài khoản"), ("ten_vai_tro", "Vai trò"), ("trang_thai_lam_viec", "Đang làm việc"), ("trang_thai_khoa", "Bị khóa")])
        search.textChanged.connect(self.table.filter)
        self.table.itemSelectionChanged.connect(
            lambda: self.edit_btn.setEnabled(
                self.table.currentRow() >= 0 and not self.table.isRowHidden(self.table.currentRow())
            )
        )
        layout.addWidget(self.table)

    def refresh(self):
        self.table.fill(self.ctrl.users())

    def edit(self, row=None):
        fields = [("ho_ten", "Họ tên", "text", True), ("so_dien_thoai", "Điện thoại", "phone", True),
                  ("email", "Email", "email", False), ("ten_dang_nhap", "Tên đăng nhập", "text", True),
                  ("ma_vai_tro", "Vai trò", "vai_tro", True), ("password", "Mật khẩu" + (" mới (bỏ trống để giữ)" if row else ""), "password", not row),
                  ("trang_thai_lam_viec", "Đang làm việc", "bool", False), ("trang_thai_khoa", "Khóa tài khoản", "bool", False)]
        dialog = FormDialog(self, "Chỉnh sửa nhân viên" if row else "Thêm nhân viên và tài khoản", fields,
            lambda d: self.ctrl.save_user(d, d["password"], row["ma_nv"] if row else None),
            values=row, options={"vai_tro": self.ctrl.options("vai_tro")})
        if dialog.exec_() == QDialog.Accepted:
            self.refresh()


class ReportPage(QWidget):
    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel("Từ ngày"))
        self.start = QDateEdit(QDate.currentDate().addDays(1 - QDate.currentDate().day()))
        self.end = QDateEdit(QDate.currentDate())
        for widget in (self.start, self.end):
            widget.setCalendarPopup(True)
            widget.setDisplayFormat("dd/MM/yyyy")
        row.addWidget(self.start)
        row.addWidget(QLabel("đến"))
        row.addWidget(self.end)
        button("Xem báo cáo", self.refresh, row, True)
        button("Cấu hình VAT & giảm giá", self.invoice_settings, row)
        row.addStretch()
        layout.addLayout(row)
        cards = QGridLayout()
        self.metrics = {}
        for index, (key, label) in enumerate([("active", "Xe đang xử lý"), ("waiting", "Phiếu chờ phụ tùng"),
            ("invoiced", "Tổng hóa đơn trong kỳ (đ)"), ("received", "Thực thu trong kỳ (đ)"),
            ("debt", "Tổng công nợ hiện tại (đ)"), ("low_stock", "Phụ tùng dưới mức tối thiểu")]):
            group = QGroupBox(label)
            box = QVBoxLayout(group)
            value = QLabel("—")
            value.setObjectName("metric")
            self.metrics[key] = value
            box.addWidget(value)
            cards.addWidget(group, index // 3, index % 3)
        layout.addLayout(cards)
        tabs = QTabWidget()
        self.daily = DataTable([("ngay", "Ngày thu tiền"), ("so_lan_thu", "Số lần thu"), ("da_thu", "Thực thu (đ)")])
        self.low = DataTable([("ten_phu_tung", "Phụ tùng cần nhập"), ("don_vi_tinh", "ĐVT"),
            ("so_luong_ton", "Tồn hiện tại"), ("muc_ton_toi_thieu", "Mức tối thiểu")])
        tabs.addTab(self.daily, "Thu tiền theo ngày")
        tabs.addTab(self.low, "Cảnh báo tồn kho")
        counts = [("so_dong", "Số dòng công"), ("so_phieu", "Số phiếu"), ("tien_cong", "Tiền công trước giảm/VAT (đ)")]
        self.services = DataTable([("ten_dich_vu", "Dịch vụ"), *counts])
        self.technicians = DataTable([("ky_thuat_vien", "Kỹ thuật viên"), *counts])
        self.overdue = DataTable([("ma_psc", "Phiếu SC"), ("bien_so", "Biển số"), ("ho_ten", "Khách hàng"),
            ("hen_giao_luc", "Hẹn giao"), ("priority", "Ưu tiên"), ("trang_thai_sua_chua", "Trạng thái")])
        tabs.addTab(self.services, "Tiền công theo dịch vụ")
        tabs.addTab(self.technicians, "Tiền công theo KTV")
        tabs.addTab(self.overdue, "Hẹn giao quá hạn")
        layout.addWidget(tabs)
        note = QLabel("Hóa đơn và tiền công tính theo ngày lập; thực thu theo ngày thu. "
                      "Mỗi dòng công tính cho một KTV được giao. Công nợ, tồn kho và hẹn giao quá hạn là số hiện tại.")
        note.setWordWrap(True)
        note.setProperty("muted", True)
        layout.addWidget(note)

    def refresh(self):
        data = self.ctrl.report(self.start.date().toPyDate(), self.end.date().toPyDate())
        for key, label in self.metrics.items():
            label.setText(display(data["summary"][key]))
        self.daily.fill(data["daily"])
        self.low.fill(data["low"])
        self.services.fill(data["services"])
        self.technicians.fill(data["technicians"])
        self.overdue.fill([{**r, "priority": PRIORITIES[r["muc_uu_tien"]]} for r in data["overdue"]])

    def invoice_settings(self):
        FormDialog(self, "Cấu hình hóa đơn", [
            ("vat_mac_dinh", "VAT mặc định (%)", "percent", True),
            ("nguong_giam_pct", "Mức giảm tối đa trước khi cần duyệt (%)", "percent", True)],
            lambda d: self.ctrl.save_invoice_settings(d["vat_mac_dinh"], d["nguong_giam_pct"]),
            self.ctrl.invoice_settings()).exec_()
