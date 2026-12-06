"""Thành phần giao diện dùng chung: biểu mẫu, bảng, thông báo và in."""
from datetime import date, datetime
from decimal import Decimal
from html import escape
import traceback
import unicodedata

import psycopg2
from PyQt5.QtCore import QDate, QDateTime, QLocale, Qt
from PyQt5.QtGui import QTextDocument
from PyQt5.QtPrintSupport import QPrinter, QPrintPreviewDialog
from PyQt5.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog,
    QDateEdit, QDateTimeEdit, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea, QSpinBox, QTableWidget,
    QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget)

from errors import LoiNghiepVu
from formatting import format_number, matches_vehicle_plate
from models.danh_muc import MAU_SAC_OPTIONS, STATUS_LABELS


NUMBER_LOCALE = QLocale(QLocale.Vietnamese, QLocale.Vietnam)


POPULAR_MODELS = {
    "toyota": ["Vios", "Camry", "Corolla Cross", "Fortuner", "Innova", "Raize", "Yaris Cross", "Veloz Cross", "Hilux", "Land Cruiser"],
    "hyundai": ["Accent", "Grand i10", "Creta", "Tucson", "Santa Fe", "Custin", "Palisade", "Elantra", "Stargazer"],
    "kia": ["Morning", "Soluto", "K3", "K5", "Sonet", "Seltos", "Sportage", "Sorento", "Carnival"],
    "honda": ["City", "Civic", "CR-V", "HR-V", "BR-V", "Brio", "Accord"],
    "mazda": ["Mazda 2", "Mazda 3", "Mazda 6", "CX-3", "CX-30", "CX-5", "CX-8", "BT-50"],
    "ford": ["Ranger", "Everest", "Territory", "Explorer", "Transit"],
    "mitsubishi": ["Xpander", "Xforce", "Outlander", "Pajero Sport", "Attrage", "Triton"],
    "vinfast": ["Fadil", "VF 3", "VF 5", "VF 6", "VF 7", "VF 8", "VF 9", "Lux A2.0", "Lux SA2.0"],
    "mercedes": ["C-Class", "E-Class", "S-Class", "GLC", "GLE", "GLS"],
    "bmw": ["3 Series", "5 Series", "7 Series", "X1", "X3", "X5", "X7"],
}


def display(value, field=""):
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "Có" if value else "Không"
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y %H:%M")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, int) and (field.startswith("ma_") or field == "nam_san_xuat"):
        return str(value)
    if isinstance(value, (int, float, Decimal)):
        return format_number(value)
    return STATUS_LABELS.get(str(value), str(value))


def status_badge(value):
    """Trả về text nhãn màu cho cột trạng thái hoạt động."""
    if isinstance(value, bool):
        return "● Hoạt động" if value else "○ Ngừng"
    return display(value)


def normalized(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold().replace("đ", "d")) if unicodedata.category(c) != "Mn")


def show_error(parent, error):
    if isinstance(error, LoiNghiepVu):
        message = str(error)
    elif isinstance(error, psycopg2.OperationalError):
        message = "Không kết nối được PostgreSQL. Hãy kiểm tra dịch vụ database và cấu hình .env."
    else:
        traceback.print_exc()
        message = "Không thực hiện được thao tác. Vui lòng tải lại dữ liệu và thử lại."
    QMessageBox.warning(parent, "Không thể thực hiện", message)


def run(parent, action):
    try:
        action()
        return True
    except Exception as exc:
        show_error(parent, exc)
        return False


def button(label, action, layout, primary=False, enabled=True):
    result = QPushButton(label)
    if primary:
        result.setProperty("primary", True)
    if not enabled:
        result.setEnabled(False)
    result.clicked.connect(lambda: run(result.window(), action))
    layout.addWidget(result)
    return result


# Các cột cần dùng badge màu (trạng thái hoạt động)
_BADGE_COLS = {"dang_hoat_dong"}

# Cột nội dung dài – sẽ là cột giãn (stretch), không phải cột cuối cùng
_STRETCH_COLS = {"email", "dia_chi", "ten_ncc", "ghi_chu", "ten_phu_tung",
                 "ten_dich_vu", "tinh_trang_ban_dau", "chan_doan_ky_thuat"}

# Cột hẹp cố định
_NARROW_COLS = {
    "ma_kh": 80, "ma_hang_xe": 70, "ma_phu_tung": 70,
    "ma_ncc": 70, "ma_dich_vu": 70, "ma_nv": 70,
    "bien_so": 110, "so_dien_thoai": 120, "nam_san_xuat": 90,
    "mau_sac": 90, "so_luong_ton": 80, "dang_hoat_dong": 100,
    "so_xe": 80,
}


class NumericTableItem(QTableWidgetItem):
    def __init__(self, label, value):
        super().__init__(label)
        self.value = value

    def __lt__(self, other):
        if isinstance(other, NumericTableItem):
            return self.value < other.value
        return super().__lt__(other)


class DataTable(QTableWidget):
    # Danh sách key cột ẩn (không hiển thị, dùng để lưu dữ liệu UserRole)
    HIDDEN_KEYS = {"ma_kh", "ma_hang_xe", "ma_ncc", "ma_phu_tung", "ma_dich_vu"}

    def __init__(self, columns, stretch_col=None, parent=None, *, numeric=False, sort_key=None):
        """
        columns: list of (key, label)
        stretch_col: index of column to stretch (None = auto-detect or last)
        """
        super().__init__(parent)
        # Lọc bỏ cột ẩn ra khỏi hiển thị nhưng vẫn giữ trong self.all_columns
        self.all_columns = columns
        self.columns = [(k, lbl) for k, lbl in columns if k not in self.HIDDEN_KEYS]

        self.setColumnCount(len(self.columns))
        self.setHorizontalHeaderLabels([label for _, label in self.columns])
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(38)
        hdr = self.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.Interactive)
        hdr.setStretchLastSection(False)
        self.setSortingEnabled(True)
        self.setMinimumHeight(160)
        self.query = ""
        self.numeric = numeric
        if sort_key is not None:
            index = next(i for i, (key, _) in enumerate(self.columns) if key == sort_key)
            hdr.setSortIndicator(index, Qt.AscendingOrder)
        # Callback bổ sung để lọc dòng (ngoài text search)
        # Signature: (row_data: dict) -> bool (True = hiển thị)
        self.extra_row_visible = None

        # Xác định cột stretch
        self._stretch_col = stretch_col
        self._auto_stretch = stretch_col is None

    def _find_stretch_col(self):
        """Tìm cột nội dung dài nhất để giãn."""
        for i, (key, _) in enumerate(self.columns):
            if key in _STRETCH_COLS:
                return i
        return len(self.columns) - 1  # fallback: cột cuối

    def fill(self, rows):
        self.setSortingEnabled(False)
        self.setRowCount(len(rows))

        # Map từ all_columns key → giá trị để lưu UserRole
        for r, row in enumerate(rows):
            # Lưu toàn bộ dict vào item đầu tiên hiển thị
            first_visible = True
            for c, (key, _) in enumerate(self.columns):
                raw = row.get(key)
                item = self.make_item(raw, c)
                item.setToolTip(item.text())
                # Màu chữ cho badge
                if key in _BADGE_COLS:
                    if isinstance(raw, bool) and raw:
                        item.setForeground(Qt.darkGreen if True else Qt.gray)
                    elif isinstance(raw, bool):
                        item.setForeground(Qt.gray)
                if first_visible:
                    item.setData(Qt.UserRole, dict(row))
                    first_visible = False
                self.setItem(r, c, item)

        self.resizeColumnsToContents()

        # Tính cột stretch
        stretch_idx = self._find_stretch_col() if self._auto_stretch else self._stretch_col

        hdr = self.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.Interactive)

        for c, (key, _) in enumerate(self.columns):
            if c == stretch_idx:
                hdr.setSectionResizeMode(c, QHeaderView.Stretch)
            elif key in _NARROW_COLS:
                w = max(_NARROW_COLS[key], self.columnWidth(c))
                hdr.setSectionResizeMode(c, QHeaderView.Fixed)
                self.setColumnWidth(c, min(w, 200))
            else:
                self.setColumnWidth(c, min(300, max(90, self.columnWidth(c) + 14)))

        self.setSortingEnabled(True)
        self.filter(self.query)

    def make_item(self, value, column):
        key = self.columns[column][0]
        label = status_badge(value) if key in _BADGE_COLS else display(value, key)
        if self.numeric and isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
            item = NumericTableItem(label, value)
            if not key.startswith("ma_"):
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            return item
        return QTableWidgetItem(label)

    def selected(self):
        if self.currentRow() < 0 or self.isRowHidden(self.currentRow()):
            raise LoiNghiepVu("Vui lòng chọn một dòng trong danh sách.")
        item = self.item(self.currentRow(), 0)
        if not item:
            raise LoiNghiepVu("Danh sách chưa có dữ liệu.")
        return item.data(Qt.UserRole)

    def filter(self, query):
        self.query = query
        words = normalized(query).split()
        for row in range(self.rowCount()):
            item0 = self.item(row, 0)
            # Kiểm tra extra_row_visible (ví dụ: bộ lọc trạng thái)
            extra_ok = True
            if self.extra_row_visible and item0:
                row_data = item0.data(Qt.UserRole) or {}
                extra_ok = self.extra_row_visible(row_data)
            # Kiểm tra text search
            content = normalized(" ".join(
                self.item(row, c).text() for c in range(self.columnCount())
                if self.item(row, c)
            ))
            record = item0.data(Qt.UserRole) if item0 else None
            plate = (record or {}).get("bien_so")
            text_ok = all(word in content for word in words) or (plate and matches_vehicle_plate(plate,query))
            self.setRowHidden(row, not (extra_ok and text_ok))


def center_dialog(dialog):
    parent = dialog.parentWidget()
    if parent is None:
        return
    area = parent.window().frameGeometry()
    screen = parent.screen().availableGeometry()
    width, height = dialog.width(), dialog.height()
    x = max(screen.left(), min(area.center().x()-width//2, screen.right()-width+1))
    y = max(screen.top(), min(area.center().y()-height//2, screen.bottom()-height+1))
    dialog.move(x, y)


class CenteredDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)

    def showEvent(self, event):
        super().showEvent(event)
        if self.isWindow():
            center_dialog(self)


class DecimalSpinBox(QDoubleSpinBox):
    def textFromValue(self, value):
        text = super().textFromValue(value)
        zero_fraction = self.locale().decimalPoint() + "0" * self.decimals()
        return text.removesuffix(zero_fraction) if self.decimals() else text


class FormDialog(CenteredDialog):
    """Giữ biểu mẫu mở khi dữ liệu chưa hợp lệ hoặc ghi database thất bại."""
    def __init__(self, parent, title, fields, submit, values=None, options=None):
        super().__init__(parent)
        # Bỏ nút ? của Qt
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setWindowTitle(title)
        self.setMinimumWidth(500)
        self.submit = submit
        self.fields = fields
        self.inputs = {}
        self.result_value = None
        values, options = values or {}, options or {}
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(14)
        for key, label, kind, required in fields:
            value = values.get(key)
            if kind == "bool":
                widget = QCheckBox()
                widget.setChecked(bool(values.get(key, key != "trang_thai_khoa")))
            elif kind in ("int", "year"):
                widget = QSpinBox()
                widget.setLocale(NUMBER_LOCALE)
                widget.setRange(0, 2100 if kind == "year" else 2147483647)
                if kind == "year":
                    widget.setSpecialValueText("Chưa rõ")
                widget.setValue(int(value or 0))
                widget.setGroupSeparatorShown(kind != "year")
            elif kind in ("money", "hours", "percent", "work_hours"):
                widget = DecimalSpinBox()
                widget.setLocale(NUMBER_LOCALE)
                widget.setRange(0, 100 if kind == "percent" else 99.9 if kind == "hours" else 9999999999)
                widget.setDecimals(1 if kind == "hours" else 2)
                widget.setValue(float(value or 0))
                widget.setGroupSeparatorShown(True)
            elif kind in ("date", "datetime"):
                if kind == "date":
                    widget = QDateEdit(QDate(value.year, value.month, value.day) if value else QDate.currentDate())
                    widget.setDisplayFormat("dd/MM/yyyy")
                else:
                    widget = QDateTimeEdit(QDateTime(value) if value else QDateTime.currentDateTime())
                    widget.setDisplayFormat("dd/MM/yyyy HH:mm")
                widget.setCalendarPopup(True)
            elif kind == "memo":
                widget = QTextEdit()
                widget.setAcceptRichText(False)
                widget.setPlainText(str(value or ""))
                widget.setMaximumHeight(110)
            elif kind == "color":
                # Dropdown màu sắc + tùy chọn Khác (nhập tự do)
                widget = _ColorWidget(value)
            elif key == "doi_xe":
                widget = QComboBox()
                widget.setEditable(True)
                widget.setInsertPolicy(QComboBox.NoInsert)
                widget.addItem("Chọn hoặc nhập dòng xe…", "")
                if value:
                    widget.setEditText(str(value))
            elif kind == "customer_type":
                widget = QComboBox()
                for customer_type in ("Cá nhân", "Doanh nghiệp"):
                    widget.addItem(customer_type, customer_type)
                if value:
                    widget.setCurrentIndex(widget.findData(value))
            elif kind in options:
                widget = QComboBox()
                widget.addItem("Chọn " + label.lower() + "…", None)
                for option in options[kind]:
                    widget.addItem(display(option["label"]), option["id"])
                    if "busy" in option:
                        from PyQt5.QtGui import QColor
                        color = QColor("#98400e" if option["busy"] else "#087343")
                        widget.setItemData(widget.count()-1, color, Qt.ForegroundRole)
                if value is not None:
                    index = widget.findData(value)
                    if index < 0:
                        widget.addItem(f"{value} (đang ngừng hoạt động)", value)
                        index = widget.count() - 1
                    widget.setCurrentIndex(index)
            else:
                widget = QLineEdit(display(value) if kind == "optional_date" and value else str(value or ""))
                if kind == "password":
                    widget.setEchoMode(QLineEdit.Password)
                if kind == "plate" and value:
                    widget.setReadOnly(True)
                widget.setMaxLength(4000 if kind == "memo" else 255)
            widget.setObjectName(key)
            self.inputs[key] = widget
            if kind == "khach_hang" and getattr(parent, "ctrl", None):
                row_box = QHBoxLayout()
                row_box.addWidget(widget, 1)
                add_kh_btn = QPushButton("+")
                add_kh_btn.setToolTip("Thêm nhanh khách hàng mới")
                add_kh_btn.setFixedWidth(28)
                add_kh_btn.clicked.connect(lambda _, w=widget, l=label: self._quick_add_customer(w, l))
                row_box.addWidget(add_kh_btn)
                form.addRow(label + (" *" if required else ""), row_box)
            else:
                form.addRow(label + (" *" if required else ""), widget)

        # Liên kết Hãng xe và Dòng xe (Toyota -> Vios, Camry...)
        if "ma_hang_xe" in self.inputs and "doi_xe" in self.inputs:
            hang_w = self.inputs["ma_hang_xe"]
            if isinstance(hang_w, QComboBox):
                hang_w.currentIndexChanged.connect(self._on_hang_xe_changed)
                self._on_hang_xe_changed()
        if len(fields) > 8:
            body = QWidget()
            body.setLayout(form)
            scroll = QScrollArea()
            scroll.setWidget(body)
            scroll.setWidgetResizable(True)
            layout.addWidget(scroll)
            self.resize(760, 620)
        else:
            layout.addLayout(form)
        note = QLabel("* Thông tin bắt buộc")
        note.setProperty("muted", True)
        layout.addWidget(note)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setStyleSheet("color: #b42318;")
        layout.addWidget(self.error)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        save_btn = self.buttons.button(QDialogButtonBox.Save)
        save_btn.setText("Lưu")
        save_btn.setProperty("primary", True)
        save_btn.style().unpolish(save_btn)
        save_btn.style().polish(save_btn)
        self.buttons.button(QDialogButtonBox.Cancel).setText("Hủy")
        self.buttons.accepted.connect(self.save)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

    def keyPressEvent(self, event):
        # Enter/Return → lưu; Esc → hủy (đã mặc định)
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.save()
        else:
            super().keyPressEvent(event)

    def _on_hang_xe_changed(self):
        hang_combo = self.inputs.get("ma_hang_xe")
        doi_combo = self.inputs.get("doi_xe")
        if isinstance(hang_combo, QComboBox) and isinstance(doi_combo, QComboBox) and doi_combo.isEditable():
            txt = hang_combo.currentText().lower()
            models = []
            for brand, list_models in POPULAR_MODELS.items():
                if brand in txt:
                    models = list_models
                    break
            cur_text = doi_combo.currentText().strip()
            doi_combo.clear()
            doi_combo.addItem("Chọn hoặc nhập dòng xe…", "")
            for m in models:
                doi_combo.addItem(m, m)
            if cur_text and cur_text != "Chọn hoặc nhập dòng xe…":
                doi_combo.setEditText(cur_text)

    def _quick_add_customer(self, combo, label):
        from models.danh_muc import CATALOGS
        ctrl = getattr(self.parent(), "ctrl", None)
        if not ctrl:
            return
        fields = CATALOGS["khach_hang"]["fields"]
        def _save(d):
            new_id = ctrl.save_catalog("khach_hang", d)
            return new_id
        dlg = FormDialog(self, "Thêm khách hàng mới", fields, _save)
        if dlg.exec_() == QDialog.Accepted and dlg.result_value:
            new_id = dlg.result_value
            opts = ctrl.options("khach_hang")
            combo.clear()
            combo.addItem("Chọn " + label.lower() + "…", None)
            for opt in opts:
                combo.addItem(display(opt["label"]), opt["id"])
            idx = combo.findData(new_id)
            if idx >= 0:
                combo.setCurrentIndex(idx)

    def data(self):
        data = {}
        for key, _, kind, _ in self.fields:
            widget = self.inputs[key]
            if isinstance(widget, QCheckBox):
                value = widget.isChecked()
            elif isinstance(widget, _ColorWidget):
                value = widget.value()
            elif isinstance(widget, QComboBox):
                value = widget.currentText().strip() if widget.isEditable() else widget.currentData()
            elif isinstance(widget, QDoubleSpinBox):
                value = Decimal(str(widget.value()))
            elif isinstance(widget, QSpinBox):
                value = widget.value()
            elif kind == "date":
                value = widget.date().toPyDate()
            elif kind == "datetime":
                value = widget.dateTime().toPyDateTime()
            elif isinstance(widget, QTextEdit):
                value = widget.toPlainText()
            else:
                value = widget.text()
            data[key] = value
        return data

    def save(self):
        self.buttons.setEnabled(False)
        try:
            data = self.data()
            for key, label, _, required in self.fields:
                if required and (data[key] is None or isinstance(data[key], str) and not data[key].strip()):
                    raise LoiNghiepVu(f"Vui lòng nhập hoặc chọn {label.lower()}.")
            self.result_value = self.submit(data)
            self.accept()
        except LoiNghiepVu as exc:
            self.error.setText(str(exc))
        except Exception as exc:
            show_error(self, exc)
        finally:
            self.buttons.setEnabled(True)


class _ColorWidget(QWidget):
    """Widget chọn màu: dropdown chuẩn + ô nhập tự do khi chọn 'Khác'."""
    def __init__(self, current=None, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.combo = QComboBox()
        self.combo.addItem("— Chưa chọn —", "")
        for color in MAU_SAC_OPTIONS:
            self.combo.addItem(color, color)
        self.combo.setMinimumWidth(130)
        self.custom = QLineEdit()
        self.custom.setPlaceholderText("Nhập màu khác…")
        self.custom.setMaxLength(30)
        layout.addWidget(self.combo)
        layout.addWidget(self.custom)

        # Chọn giá trị hiện tại
        if current:
            idx = self.combo.findData(current)
            if idx >= 0:
                self.combo.setCurrentIndex(idx)
                self.custom.setVisible(False)
            else:
                # Màu không có trong danh sách → chọn "Khác" và điền vào ô
                idx = self.combo.findData("Khác")
                self.combo.setCurrentIndex(idx if idx >= 0 else 0)
                self.custom.setText(current)
                self.custom.setVisible(True)
        else:
            self.custom.setVisible(False)

        self.combo.currentIndexChanged.connect(self._on_change)

    def _on_change(self):
        is_other = self.combo.currentData() == "Khác"
        self.custom.setVisible(is_other)
        if not is_other:
            self.custom.clear()

    def value(self):
        v = self.combo.currentData()
        if v == "Khác":
            return self.custom.text().strip() or None
        return v or None


def table_html(columns, rows):
    heads = "".join(f"<th>{escape(label)}</th>" for _, label in columns)
    body = "".join("<tr>" + "".join(f"<td>{escape(display(row.get(key), key))}</td>" for key, _ in columns) + "</tr>" for row in rows)
    return f"<table width='100%' cellspacing='0' cellpadding='7' border='1'><tr>{heads}</tr>{body}</table>"


def print_preview(parent, title, content):
    document = QTextDocument()
    document.setHtml("<html><head><style>body{font-family:'Segoe UI';font-size:10pt;}th{background:#e8eff4;}h1{color:#103747;}table{border-collapse:collapse;}</style></head><body>"
                     f"<h1>GARAGE XE</h1><h2>{escape(title)}</h2>{content}</body></html>")
    printer = QPrinter(QPrinter.HighResolution)
    printer.setDocName(title)
    preview = QPrintPreviewDialog(printer, parent)
    preview.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
    preview.setWindowTitle(title)
    preview.resize(1000, 760)
    preview.paintRequested.connect(document.print_)
    center_dialog(preview)
    preview.exec_()


def toolbar(layout, placeholder="Tìm kiếm…"):
    row = QHBoxLayout()
    search = QLineEdit()
    search.setPlaceholderText(placeholder)
    search.setClearButtonEnabled(True)
    row.addWidget(search, 1)
    layout.addLayout(row)
    return row, search
