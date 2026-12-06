from base64 import b64encode
from decimal import Decimal
from html import escape

from PyQt5.QtCore import QDateTime, QSignalBlocker, Qt
from PyQt5.QtWidgets import (QApplication, QCheckBox, QComboBox, QCompleter, QDateTimeEdit, QDialog, QDialogButtonBox,
    QFileDialog, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox,
    QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QSplitter, QStackedWidget, QTabWidget, QTextEdit,
    QVBoxLayout, QWidget)

from config import ODO_MAX_KM
from errors import LoiNghiepVu, XacNhanHenGan, XacNhanODOCao
from formatting import format_number, matches_vehicle_plate
from models.danh_muc import PRIORITIES, STATUS_LABELS
from models.nghiem_thu import CHECKLIST, OPTIONAL_CHECKLIST
from models.repair_detail import (FUEL_LEVELS, INTAKE_DAMAGE, MAINTENANCE_CHECKS, MAX_ODOMETER_KM, SCHEDULABLE, default_delivery,
                                  duplicate_services, financial_summary)
from models.trang_thai import TERMINAL_REPAIR_STATES, TrangThaiCongViec as CV, TrangThaiPhieu as P, VaiTro as V
from views.repair_attachments import SignaturePad, load_evidence, view_attachment
from views.repair_widgets import RepairTable
from views.widgets import (NUMBER_LOCALE, CenteredDialog, DataTable, FormDialog, button, center_dialog, display, print_preview,
                           run, table_html, toolbar)
from views.workflow_dialogs import handover_form, inspection_form, schedule_form, stop_form, waiting_form


ORDER_COLUMNS = [("ma_psc", "Phiếu SC"), ("bien_so", "Biển số"), ("ho_ten", "Khách hàng"),
    ("so_dien_thoai", "Điện thoại"), ("ngay_tiep_nhan", "Tiếp nhận"), ("trang_thai_sua_chua", "Trạng thái"),
    ("hen_giao_luc", "Hẹn giao"), ("priority", "Ưu tiên"), ("late_label", "Tiến độ hẹn")]
SERVICE_COLUMNS = [("ma_ctdv", "Mã"), ("ten_dich_vu", "Dịch vụ"), ("loai_hang_muc", "Loại"),
    ("da_duyet", "Đã duyệt"), ("so_luong", "SL"), ("don_gia_cong_thoi_diem", "Đơn giá"),
    ("thanh_tien", "Thành tiền"), ("ktv", "Kỹ thuật viên"), ("trang_thai_cong_viec", "Tiến độ"),
    ("tien_tinh", "Tiền công tính")]
PART_COLUMNS = [("ma_ctbg", "Mã"), ("ten_phu_tung", "Phụ tùng"), ("loai_hang_muc", "Loại"),
    ("da_duyet", "Đã duyệt"), ("so_luong_du_kien", "SL dự kiến"), ("don_gia_ban_du_kien", "Đơn giá"),
    ("thanh_tien_du_kien", "Thành tiền"), ("so_luong_ton", "Tồn kho"), ("da_xuat", "Đã xuất ròng / loại PT")]
USED_COLUMNS = [("ma_ctpt", "Mã xuất"), ("ten_phu_tung", "Phụ tùng"), ("ngay_xuat", "Ngày xuất"),
    ("so_luong_xuat", "Đã xuất"), ("so_luong_da_tra", "Đã trả"), ("so_luong_thuc_dung", "Thực dùng"),
    ("don_gia_ban_thoi_diem", "Giá bán"), ("thanh_tien_thuc", "Tiền thực dùng")]

# Quick tag chips cho ô tình trạng ban đầu
_QUICK_TAGS = [
    "Thay dầu", "Bảo dưỡng định kỳ", "Phanh kêu",
    "Điều hòa yếu", "Đèn báo lỗi", "Kiểm tra gầm",
]


class _KanbanCard(QFrame):
    """Thẻ Kanban đại diện cho 1 phiếu sửa chữa."""
    def __init__(self, order, on_click):
        super().__init__()
        self.order = order
        self.on_click = on_click
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("""
            QFrame {
                background: #ffffff;
                border: 1px solid #dcdde1;
                border-radius: 6px;
                padding: 6px;
            }
            QFrame:hover {
                border-color: #26a69a;
                background: #f7fcfc;
            }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 7, 8, 7)
        layout.setSpacing(4)

        # Hàng 1: Mã phiếu + Cảnh báo ngâm phiếu + Độ ưu tiên
        h1 = QHBoxLayout()
        stale_tag = " ⚠ >24h" if order.get("is_stale") else ""
        code_lbl = QLabel(f"#{order['ma_psc']}{stale_tag}")
        code_lbl.setStyleSheet(f"font-weight: bold; color: {'#e74c3c' if order.get('is_stale') else '#00796b'}; font-size: 12px;")
        h1.addWidget(code_lbl)
        h1.addStretch()

        prio = PRIORITIES.get(order.get("muc_uu_tien", 0), "")
        if prio and prio != "Bình thường":
            prio_lbl = QLabel(prio)
            prio_lbl.setStyleSheet("background: #ffebee; color: #c62828; border-radius: 3px; padding: 1px 4px; font-size: 10px; font-weight: bold;")
            h1.addWidget(prio_lbl)
        layout.addLayout(h1)

        # Hàng 2: Biển số & Dòng xe
        doi_xe = f" · {order['doi_xe']}" if order.get("doi_xe") else ""
        plate_lbl = QLabel(f"{order.get('bien_so', '')}{doi_xe}")
        plate_lbl.setStyleSheet("font-weight: 600; color: #2c3e50; font-size: 12px;")
        layout.addWidget(plate_lbl)

        # Hàng 3: Khách hàng & SĐT
        cust_lbl = QLabel(f"👤 {order.get('ho_ten', '')} ({order.get('so_dien_thoai', '')})")
        cust_lbl.setStyleSheet("color: #7f8c8d; font-size: 11px;")
        layout.addWidget(cust_lbl)

        # Hàng 4: Hẹn giao / Tiến độ hẹn
        late_lbl = order.get("late_label", "")
        if late_lbl:
            color = "#c0392b" if "Quá hạn" in late_lbl else "#d35400" if "trễ" in late_lbl else "#27ae60"
            due_lbl = QLabel(f"⏱ {late_lbl}")
            due_lbl.setStyleSheet(f"color: {color}; font-size: 11px; font-weight: bold;")
            layout.addWidget(due_lbl)

        # Hàng 5: Tổng tiền
        total = (order.get("tong_tien_dich_vu") or 0) + (order.get("tong_tien_phu_tung") or 0)
        total_lbl = QLabel(f"{format_number(total)} đ")
        total_lbl.setStyleSheet("color: #00796b; font-weight: bold; font-size: 12px;")
        total_lbl.setAlignment(Qt.AlignRight)
        layout.addWidget(total_lbl)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.on_click(self.order["ma_psc"])
        super().mousePressEvent(event)


class _KanbanColumn(QFrame):
    """Cột trạng thái trong Kanban board."""
    def __init__(self, title, color_bg, color_border, on_card_click):
        super().__init__()
        self.on_card_click = on_card_click
        self.setStyleSheet(f"""
            QFrame#kanbanCol {{
                background: {color_bg};
                border: 1px solid {color_border};
                border-radius: 8px;
            }}
        """)
        self.setObjectName("kanbanCol")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 8, 6, 8)
        layout.setSpacing(6)

        self.header = QLabel(title)
        self.header.setStyleSheet("font-weight: bold; font-size: 13px; color: #2c3e50; padding: 2px 4px;")
        layout.addWidget(self.header)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setStyleSheet("background: transparent;")

        self.card_container = QWidget()
        self.card_container.setStyleSheet("background: transparent;")
        self.card_layout = QVBoxLayout(self.card_container)
        self.card_layout.setContentsMargins(0, 0, 0, 0)
        self.card_layout.setSpacing(6)
        self.card_layout.addStretch()
        self.scroll.setWidget(self.card_container)
        layout.addWidget(self.scroll, 1)

    def set_orders(self, title_base, orders):
        self.header.setText(f"{title_base} ({len(orders)})")
        while self.card_layout.count() > 1:
            child = self.card_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        for idx, o in enumerate(orders):
            card = _KanbanCard(o, self.on_card_click)
            self.card_layout.insertWidget(idx, card)


class _KanbanBoard(QWidget):
    """Bảng Kanban 5 cột trạng thái theo quy trình garage."""
    COLUMNS_DEF = [
        ("cho_bao_gia", "Chờ báo giá", "#f0f9ff", "#b9e6fe", [P.CHO_BAO_GIA.value]),
        ("cho_duyet", "Chờ khách duyệt", "#fffbeb", "#fde68a", [P.CHO_DUYET_BAO_GIA.value, P.CHO_DUYET_BO_SUNG.value]),
        ("dang_sua", "Đang sửa chữa", "#f5f3ff", "#ddd6fe", [P.DANG_SUA_CHUA.value, P.CHO_PHU_TUNG.value]),
        ("cho_giao", "Chờ bàn giao", "#f0fdf4", "#bbf7d0", [P.HOAN_THANH_KY_THUAT.value, P.CHO_BAN_GIAO.value]),
        ("hoan_thanh", "Hoàn thành", "#f8fafc", "#e2e8f0", [P.DA_DONG.value, P.DA_GIAO_CON_NO.value, P.DA_HUY.value, getattr(P, 'KHACH_TU_CHOI', 'KHACH_TU_CHOI').value]),
    ]

    def __init__(self, parent, on_card_click):
        super().__init__(parent)
        self.on_card_click = on_card_click
        self.cols = {}
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(8)
        for key, title, bg, border, _ in self.COLUMNS_DEF:
            col = _KanbanColumn(title, bg, border, self.on_card_click)
            layout.addWidget(col, 1)
            self.cols[key] = col

    def fill(self, orders):
        grouped = {key: [] for key, _, _, _, _ in self.COLUMNS_DEF}
        for o in orders:
            st = o.get("trang_thai_sua_chua")
            placed = False
            for key, _, _, _, states in self.COLUMNS_DEF:
                if st in states:
                    grouped[key].append(o)
                    placed = True
                    break
            if not placed:
                grouped["hoan_thanh"].append(o)
        for key, title, _, _, _ in self.COLUMNS_DEF:
            self.cols[key].set_orders(title, grouped[key])


class OrdersPage(QWidget):
    def __init__(self, ctrl, history=False, open_detail=None):
        super().__init__()
        self.ctrl, self.history = ctrl, history
        self.open_detail = open_detail
        layout = QVBoxLayout(self)
        row, self.search = toolbar(layout, "Tìm biển số, tên khách, số điện thoại, mã phiếu…")

        # Toggle giữa Xe đang sửa chữa và Lịch sử
        self.scope_toggle = QComboBox()
        self.scope_toggle.addItems(["Xe đang trong xưởng", "Lịch sử đã đóng & đã giao"])
        self.scope_toggle.setCurrentIndex(1 if history else 0)
        self.scope_toggle.currentIndexChanged.connect(self._on_scope_changed)
        row.insertWidget(0, self.scope_toggle)

        # Chuyển đổi giữa Dạng Bảng và Dạng Kanban
        self.view_toggle = QComboBox()
        self.view_toggle.addItems(["📋 Dạng Bảng", "📊 Dạng Kanban"])
        self.view_toggle.currentIndexChanged.connect(self._on_view_changed)
        row.insertWidget(1, self.view_toggle)

        self.status = QComboBox()
        self.status.addItem("Tất cả trạng thái", "")
        for state in P:
            self.status.addItem(STATUS_LABELS[state.value], state.value)
        row.addWidget(self.status)

        self.overdue = QComboBox()
        self.overdue.addItems(["Mọi lịch giao", "Chỉ quá hạn", "Sẵn sàng giao"])
        row.addWidget(self.overdue)
        self.overdue.currentIndexChanged.connect(lambda _: run(self, self.refresh))

        if not history and ctrl.allowed(V.TIEP_NHAN):
            button("Tiếp nhận xe", self.receive, row, True)
        button("Mở phiếu", self.open_order, row)
        button("Tải lại", self.refresh, row)

        # Container chứa Bảng và Kanban
        self.stack = QStackedWidget()
        self.table = DataTable(ORDER_COLUMNS)
        self.table.doubleClicked.connect(lambda _: run(self, self.open_order))
        self.kanban = _KanbanBoard(self, on_card_click=self.show_order)
        self.stack.addWidget(self.table)
        self.stack.addWidget(self.kanban)
        layout.addWidget(self.stack, 1)

        self.search.textChanged.connect(self.filter)
        self.status.currentIndexChanged.connect(self.filter)

        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setProperty("muted", True)
        layout.addWidget(self.note)

    def _on_scope_changed(self, idx):
        self.history = (idx == 1)
        self.refresh()

    def _on_view_changed(self, idx):
        self.stack.setCurrentIndex(idx)

    def refresh(self):
        rows = self.ctrl.orders()
        if not self.history:
            rows = [r for r in rows if r["trang_thai_sua_chua"] not in TERMINAL_REPAIR_STATES]
        if self.overdue.currentIndex() == 1:
            rows = [r for r in rows if r["qua_hen"]]
        elif self.overdue.currentIndex() == 2:
            rows = [r for r in rows if r.get("san_sang_giao")]

        now = self.ctrl.repair_clock() if rows else None
        stale_count = 0
        overdue_count = sum(1 for r in rows if r.get("qua_hen"))

        enriched = []
        for r in rows:
            hen = r.get("hen_hieu_luc") or r.get("hen_giao_luc")
            st = r.get("trang_thai_sua_chua")
            late_label = ""
            if st in TERMINAL_REPAIR_STATES:
                late_label = "Đã xong"
            elif r.get("qua_hen"):
                if hen and now:
                    diff = now - hen
                    days = diff.days
                    hours = int(diff.total_seconds() // 3600)
                    late_label = f"Quá hạn {days} ngày" if days > 0 else f"Quá hạn {hours}h"
                else:
                    late_label = "Quá hạn"
            elif hen and now:
                diff = hen - now
                if diff.total_seconds() > 0:
                    hours = int(diff.total_seconds() // 3600)
                    mins = int((diff.total_seconds() % 3600) // 60)
                    if hours < 4:
                        late_label = f"Sắp trễ ({hours}h {mins}p)"
                    elif hours < 24:
                        late_label = f"Còn {hours}h {mins}p"
                    else:
                        days = hours // 24
                        late_label = f"Còn {days} ngày"

            is_stale = False
            if st == P.CHO_BAO_GIA.value:
                tn = r.get("ngay_tiep_nhan")
                if tn and hasattr(tn, "timestamp") and (now - tn).total_seconds() > 86400:
                    is_stale = True
                    stale_count += 1

            enriched.append({
                **r,
                "is_stale": is_stale,
                "hen_giao_luc": hen,
                "priority": PRIORITIES.get(r.get("muc_uu_tien", 0), "Bình thường"),
                "late_label": late_label,
            })

        self._cached_enriched = enriched
        self.table.fill(enriched)
        self.kanban.fill(enriched)
        self.filter()

        msg = f"{len(rows)} phiếu"
        if overdue_count > 0:
            msg += f" · ⚠ {overdue_count} xe quá hạn hẹn giao"
        if stale_count > 0:
            msg += f" · ⚠ {stale_count} phiếu chờ báo giá > 24h"
        msg += " · Nhấp đúp (hoặc nhấp thẻ Kanban) để xem chi tiết phiếu."
        self.note.setText(msg)

    def filter(self, *_):
        query = self.search.text().strip().lower()
        state = self.status.currentData()
        self.table.filter(query)

        filtered_for_kanban = []
        for r in getattr(self, "_cached_enriched", []):
            match_state = (not state) or (r.get("trang_thai_sua_chua") == state)
            match_query = True
            if query:
                search_text = f"{r.get('bien_so', '')} {r.get('ho_ten', '')} {r.get('so_dien_thoai', '')} {r.get('ma_psc', '')} {r.get('doi_xe', '')}".lower()
                match_query = query in search_text
            if match_state and match_query:
                filtered_for_kanban.append(r)

        self.kanban.fill(filtered_for_kanban)

        if state:
            for index in range(self.table.rowCount()):
                row = self.table.item(index, 0).data(Qt.UserRole)
                if row and row.get("trang_thai_sua_chua") != state:
                    self.table.setRowHidden(index, True)

    def open_queue(self, queue):
        self.search.clear()
        with QSignalBlocker(self.status), QSignalBlocker(self.overdue):
            state = P.CHO_PHU_TUNG.value if queue == "waiting" else ""
            self.status.setCurrentIndex(self.status.findData(state))
            self.overdue.setCurrentIndex(2 if queue == "ready" else 0)
        self.refresh()

    def receive(self):
        dialog = _ReceiveDialog(self, self.ctrl)
        if dialog.exec_() == QDialog.Accepted and dialog.result_order_id:
            self.refresh()
            self.show_order(dialog.result_order_id)

    def open_order(self):
        order_id = self.table.selected()["ma_psc"]
        self.show_order(order_id)

    def show_order(self, order_id):
        if self.open_detail:
            self.open_detail(order_id)


# ---------------------------------------------------------------------------
# Dialog tiếp nhận xe với ODO, Quick tags, Nhiên liệu, Ngoại thất & Hẹn giao
# ---------------------------------------------------------------------------
def print_intake_record(parent, row):
    fields = [("bien_so", "Biển số"), ("ho_ten", "Khách hàng"), ("so_dien_thoai", "Điện thoại"),
              ("ngay_tiep_nhan", "Ngày nhận"), ("so_odo", "ODO (km)"), ("tinh_trang_ban_dau", "Tình trạng ban đầu"),
              ("nguoi_mang_xe", "Người mang xe"), ("muc_nhien_lieu", "Nhiên liệu"), ("tinh_trang_ngoai_that", "Ngoại thất"),
              ("tai_san_de_lai", "Tài sản để lại"), ("so_chia_khoa", "Số chìa khóa"), ("giu_phu_tung_cu", "Giữ phụ tùng cũ")]
    content = "".join(f"<p><b>{label}:</b> {escape(display(row[key],key))}</p>" for key,label in fields)
    if row["hu_hong"]:
        content += f"<p><b>Hư hỏng:</b> {escape(', '.join(row['hu_hong']))}</p>"
    if row["chu_ky"]:
        content += f'<p><img width="320" src="data:image/png;base64,{b64encode(row["chu_ky"]).decode()}" /></p>'
    content += "<p>Người mang xe ____________________ &nbsp;&nbsp; Nhân viên tiếp nhận ____________________</p>"
    print_preview(parent, f"Phiếu tiếp nhận #{row['ma_phieu_tn']}",content)


class _ReceiveDialog(CenteredDialog):
    """Dialog tiếp nhận xe: QCompleter, ODO kiểm soát, quick tag chips, nhiên liệu & ngoại thất, panel gợi ý bảo dưỡng."""

    def __init__(self, parent, ctrl, booking=None):
        super().__init__(parent)
        self.booking = booking
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.ctrl = ctrl
        self.result_order_id = None
        self.oil_requested = False
        self.setWindowTitle("Tiếp nhận xe vào xưởng")
        self.setMinimumWidth(820)
        self.photo_paths = []

        root_layout = QVBoxLayout(self)
        root_layout.setSpacing(10)

        main_row = QHBoxLayout()
        main_row.setSpacing(14)

        # CỘT TRÁI: Form tiếp nhận
        left_box = QWidget()
        layout = QVBoxLayout(left_box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        grid.addWidget(QLabel("Xe *"), 0, 0)

        car_vbox = QVBoxLayout()
        car_vbox.setSpacing(4)

        search_row = QHBoxLayout()
        self.car_search_edit = QLineEdit()
        self.car_search_edit.setPlaceholderText("Tìm biển số, SĐT hoặc tên khách…")
        self.car_search_edit.setClearButtonEnabled(True)
        self.car_search_edit.textChanged.connect(self._filter_cars)
        search_row.addWidget(self.car_search_edit, 1)

        add_car_btn = QPushButton("+ Thêm xe mới")
        add_car_btn.setToolTip("Thêm xe hoặc chủ xe mới nếu chưa có trong hệ thống")
        add_car_btn.clicked.connect(self._quick_add_car)
        search_row.addWidget(add_car_btn)
        car_vbox.addLayout(search_row)

        combo_row = QHBoxLayout()
        self.plate_combo = QComboBox()
        self.plate_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.plate_combo.setMinimumContentsLength(18)
        self._all_xe_opts = ctrl.options("xe")
        for opt in self._all_xe_opts:
            self.plate_combo.addItem(opt["label"], opt["id"])
        self.plate_combo.currentIndexChanged.connect(self._on_xe_changed)
        combo_row.addWidget(self.plate_combo, 1)

        self.car_count_lbl = QLabel(f"({len(self._all_xe_opts)} xe)")
        self.car_count_lbl.setStyleSheet("color: #64748b; font-size: 11px;")
        combo_row.addWidget(self.car_count_lbl)
        car_vbox.addLayout(combo_row)

        grid.addLayout(car_vbox, 0, 1)

        # ODO spinbox
        grid.addWidget(QLabel("Số ODO (km) *"), 1, 0)
        self.odo_spin = QSpinBox()
        self.odo_spin.setLocale(NUMBER_LOCALE)
        self.odo_spin.setRange(0, MAX_ODOMETER_KM)
        self.odo_spin.setSpecialValueText("Chưa nhập")
        self.odo_spin.setSingleStep(100)
        self.odo_spin.setGroupSeparatorShown(True)
        grid.addWidget(self.odo_spin, 1, 1)
        self.odo_warn = QLabel()
        self.odo_warn.setStyleSheet("color: #e67e22; font-size: 11px;")
        self.odo_warn.setWordWrap(True)
        grid.addWidget(self.odo_warn, 2, 1)
        self.odo_spin.valueChanged.connect(self._check_odo)
        self._last_odo = None

        # Mức nhiên liệu
        grid.addWidget(QLabel("Mức nhiên liệu"), 3, 0)
        self.fuel_combo = QComboBox()
        self.fuel_combo.addItems(["Chưa chọn", *FUEL_LEVELS])
        grid.addWidget(self.fuel_combo, 3, 1)

        # Ngoại thất & tài sản để lại
        # Đính kèm ảnh lúc nhận xe
        photo_row = QHBoxLayout()
        self.photo_btn = QPushButton("📷 Chọn ảnh")
        self.photo_btn.clicked.connect(self._choose_photos)
        photo_row.addWidget(self.photo_btn)
        self.photo_lbl = QLabel("Chưa chọn ảnh")
        self.photo_lbl.setStyleSheet("color: #7f8c8d; font-size: 11px;")
        photo_row.addWidget(self.photo_lbl, 1)

        # Hẹn giao
        grid.addWidget(QLabel("Hẹn giao xe"), 6, 0)
        hen_row = QHBoxLayout()
        self.hen_chk = QCheckBox("Hẹn giờ giao")
        now = ctrl.repair_clock()
        self.hen_edit = QDateTimeEdit(QDateTime(default_delivery(now)))
        self.hen_edit.setMinimumDateTime(QDateTime(now))
        self.hen_edit.setCalendarPopup(True)
        self.hen_edit.setDisplayFormat("dd/MM/yyyy HH:mm")
        self.hen_edit.setEnabled(False)
        self.hen_chk.toggled.connect(self.hen_edit.setEnabled)
        hen_row.addWidget(self.hen_chk)
        hen_row.addWidget(self.hen_edit, 1)
        grid.addLayout(hen_row, 6, 1)

        layout.addLayout(grid)
        self.intake_steps = QStackedWidget()
        self.intake_steps.addWidget(left_box)
        inspection_page = QWidget()
        inspection_layout = QVBoxLayout(inspection_page)
        inspection_layout.addLayout(photo_row)
        self.intake_steps.addWidget(inspection_page)
        self.exterior_edit = QLineEdit()
        self.assets_edit = QLineEdit()
        self.driver_edit = QLineEdit()
        self.driver_edit.setMaxLength(100)
        self.keys_spin = QSpinBox()
        self.keys_spin.setRange(0, 100)
        self.keep_parts = QCheckBox("Khách yêu cầu giữ phụ tùng cũ")
        self.print_on_save = QCheckBox("In biên bản sau khi lưu")
        self.signature = SignaturePad()
        self.damages = {damage: QCheckBox(damage) for damage in INTAKE_DAMAGE}
        self.intake_details = QTabWidget()
        details = QWidget()
        details_layout = QGridLayout(details)
        for i, (label, widget) in enumerate((("Ngoại thất", self.exterior_edit), ("Tài sản để lại", self.assets_edit),
                                              ("Người mang xe", self.driver_edit), ("Số chìa khóa", self.keys_spin))):
            details_layout.addWidget(QLabel(label),i,0)
            details_layout.addWidget(widget,i,1)
        details_layout.addWidget(self.keep_parts,4,1)
        self.intake_details.addTab(details,"Ngoại thất và tài sản")
        evidence = QWidget()
        evidence_layout = QVBoxLayout(evidence)
        checks = QHBoxLayout()
        for checkbox in self.damages.values():
            checks.addWidget(checkbox)
        evidence_layout.addLayout(checks)
        evidence_layout.addWidget(self.signature)
        clear = QHBoxLayout()
        clear.addWidget(QLabel("Chữ ký người mang xe"))
        button("Xóa chữ ký", self.signature.clear, clear)
        evidence_layout.addLayout(clear)
        self.intake_details.addTab(evidence,"Hư hỏng và chữ ký")
        inspection_layout.addWidget(self.intake_details)

        # Tình trạng / yêu cầu ban đầu
        inspection_layout.addWidget(QLabel("Tình trạng / yêu cầu ban đầu *"))
        self.condition_edit = QTextEdit()
        self.condition_edit.setPlaceholderText("Mô tả tình trạng xe, yêu cầu khách hàng… (tối thiểu 5 ký tự)")
        self.condition_edit.setFixedHeight(75)
        inspection_layout.addWidget(self.condition_edit)

        # Quick tag chips
        chip_row = QHBoxLayout()
        chip_row.setSpacing(4)
        for tag in _QUICK_TAGS:
            btn = QPushButton(tag)
            btn.setCheckable(False)
            btn.setProperty("chip", True)
            btn.setStyleSheet(
                "QPushButton { border: 1px solid #26a69a; border-radius: 12px; padding: 2px 10px;"
                " font-size: 11px; color: #26a69a; background: transparent; }"
                "QPushButton:hover { background: #e0f2f1; }"
            )
            btn.clicked.connect(lambda _, t=tag: self._select_intake_tag(t))
            chip_row.addWidget(btn)
        chip_row.addStretch()
        inspection_layout.addLayout(chip_row)

        self.condition_warn = QLabel()
        self.condition_warn.setStyleSheet("color: #e74c3c; font-size: 11px;")
        inspection_layout.addWidget(self.condition_warn)

        main_row.addWidget(self.intake_steps, 6)

        # CỘT PHẢI: Panel Lịch sử sửa chữa & Gợi ý bảo dưỡng định kỳ
        right_group = QGroupBox("Lịch sử xe && Gợi ý bảo dưỡng")
        right_group.setStyleSheet("QGroupBox { font-weight: bold; color: #173d4f; border: 1px solid #b2dfdb; border-radius: 6px; padding: 10px; margin-top: 6px; }")
        right_layout = QVBoxLayout(right_group)
        right_layout.setSpacing(8)

        self.hist_label = QLabel("Đang tải dữ liệu...")
        self.hist_label.setWordWrap(True)
        self.hist_label.setStyleSheet("color: #34495e; font-size: 13px;")
        right_layout.addWidget(self.hist_label)

        self.suggest_box = QLabel("")
        self.suggest_box.setWordWrap(True)
        self.suggest_box.setStyleSheet("background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 4px; padding: 8px; color: #166534; font-size: 11px;")
        right_layout.addWidget(self.suggest_box)

        self.apply_suggest_btn = QPushButton("+ Áp dụng gợi ý vào yêu cầu")
        self.apply_suggest_btn.setStyleSheet("border: 1px solid #16a34a; color: #16a34a; border-radius: 4px; padding: 4px; font-weight: 600;")
        self.apply_suggest_btn.clicked.connect(self._apply_suggest)
        right_layout.addWidget(self.apply_suggest_btn)

        right_layout.addStretch()
        main_row.addWidget(right_group, 4)

        body = QWidget()
        body.setLayout(main_row)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        root_layout.addWidget(scroll, 1)
        if parent:
            area = parent.screen().availableGeometry()
            self.resize(min(1100, area.width()-32), min(680, area.height()-56))

        # Nút hành động
        btn_row = QHBoxLayout()
        btn_row.addWidget(self.print_on_save)
        btn_row.addStretch()
        cancel_btn = QPushButton("Hủy")
        cancel_btn.clicked.connect(self.reject)
        self.step_back = button("Quay lại", lambda: self.intake_steps.setCurrentIndex(0), btn_row)
        self.save_btn = QPushButton()
        self.save_btn.setProperty("primary", True)
        self.save_btn.setDefault(True)
        self.save_btn.clicked.connect(self._next_or_submit)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(self.save_btn)
        self.intake_steps.currentChanged.connect(self._update_step)
        self._update_step(0)
        root_layout.addLayout(btn_row)

        from PyQt5.QtGui import QKeySequence
        from PyQt5.QtWidgets import QShortcut
        QShortcut(QKeySequence("Escape"), self, self.reject)

        if getattr(self, "_all_xe_opts", None):
            self._on_xe_changed(0)
        if booking:
            index = self.plate_combo.findData(booking.get("bien_so"))
            if index >= 0:
                self.plate_combo.setCurrentIndex(index)
            self.condition_edit.setPlainText(booking.get("noi_dung_yeu_cau") or "")
            self.driver_edit.setText(booking.get("ten_khach") or "")

    def _choose_photos(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Chọn ảnh xe lúc tiếp nhận", "",
            "Tệp hình ảnh (*.png *.jpg *.jpeg *.webp)"
        )
        if files:
            self.photo_paths = files
            self.photo_lbl.setText(f"Đã chọn {len(files)} ảnh")
        else:
            self.photo_paths = []
            self.photo_lbl.setText("Chưa chọn ảnh")

    def _update_step(self, index):
        self.setWindowTitle("Tiếp nhận xe · 1/2 Xe và lịch hẹn" if not index else "Tiếp nhận xe · 2/2 Tình trạng và xác nhận")
        self.save_btn.setText("Tiếp theo" if not index else "Tiếp nhận")
        self.print_on_save.setVisible(bool(index))
        self.step_back.setVisible(bool(index))

    def _next_or_submit(self):
        if self.intake_steps.currentIndex() == 1:
            self._submit()
            return
        if not self.plate_combo.currentData() or self.fuel_combo.currentIndex() == 0:
            QMessageBox.warning(self, "Thiếu thông tin", "Chọn xe và mức nhiên liệu thực tế.")
            return
        odo = self.odo_spin.value()
        if odo <= 0 or odo > ODO_MAX_KM or (self._last_odo is not None and odo < self._last_odo):
            self.odo_warn.setText(f"Kiểm tra ODO. Chỉ nhận 1–{format_number(ODO_MAX_KM)} km và không thấp hơn lịch sử.")
            self.odo_spin.setFocus()
            return
        self.intake_steps.setCurrentIndex(1)
        self.condition_edit.setFocus()

    def _select_intake_tag(self, tag):
        self._append_tag(tag)
        if tag == "Thay dầu":
            self.oil_requested = True
            service = next((row for row in self.ctrl.options("dich_vu") if row["label"].casefold() == "thay dầu động cơ"), None)
            if service and service.get("hours") and not self.hen_chk.isChecked():
                earliest = self.ctrl.repair_clock() + timedelta(hours=float(service["hours"]))
                self.hen_edit.setDateTime(QDateTime(earliest))
                self.hen_chk.setChecked(True)
                self.condition_warn.setText(f"Đã gợi ý hẹn giao {display(earliest)} theo định mức. Có thể chỉnh ở bước 1.")

    def _quick_add_car(self):
        from models.danh_muc import CATALOGS
        spec = CATALOGS["xe"]
        options = {kind: self.ctrl.options(kind) for _, _, kind, _ in spec["fields"] if kind in ("khach_hang", "hang_xe")}
        dlg = FormDialog(self, "Thêm xe mới", spec["fields"],
            lambda d: self.ctrl.save_catalog("xe", d), options=options)
        if dlg.exec_() == QDialog.Accepted and dlg.result_value:
            new_plate = dlg.result_value
            self._all_xe_opts = self.ctrl.options("xe")
            if hasattr(self, "car_search_edit"):
                self.car_search_edit.clear()
            self._filter_cars("")
            idx = self.plate_combo.findData(new_plate)
            if idx >= 0:
                self.plate_combo.setCurrentIndex(idx)

    def _filter_cars(self, query):
        from views.widgets import normalized
        query = query.strip()
        words = normalized(query).split()

        cur_id = self.plate_combo.currentData()
        matching = []
        for opt in getattr(self, "_all_xe_opts", []):
            if not words:
                matching.append(opt)
            else:
                search_target = normalized(
                    f"{opt.get('id', '')} {opt.get('label', '')} {opt.get('ho_ten', '')} "
                    f"{opt.get('so_dien_thoai', '')} {opt.get('doi_xe', '')}"
                )
                if all(w in search_target for w in words) or matches_vehicle_plate(opt["id"],query):
                    matching.append(opt)

        with QSignalBlocker(self.plate_combo):
            self.plate_combo.clear()
            for opt in matching:
                self.plate_combo.addItem(opt["label"], opt["id"])

            idx = self.plate_combo.findData(cur_id)
            if idx >= 0:
                self.plate_combo.setCurrentIndex(idx)
            elif matching:
                self.plate_combo.setCurrentIndex(0)

        count_lbl = getattr(self, "car_count_lbl", None)
        if count_lbl:
            if matching:
                count_lbl.setText(f"({len(matching)} xe)")
                count_lbl.setStyleSheet("color: #059669; font-size: 11px;")
            else:
                count_lbl.setText("(0 xe)")
                count_lbl.setStyleSheet("color: #dc2626; font-size: 11px; font-weight: bold;")

        self._on_xe_changed(self.plate_combo.currentIndex())

    def _on_xe_changed(self, _idx):
        bien_so = self.plate_combo.currentData()
        self._last_odo = None
        with QSignalBlocker(self.odo_spin):
            self.odo_spin.setValue(0)
            try:
                if bien_so:
                    self._last_odo = self.ctrl.last_odo(bien_so)
            except Exception:
                self.odo_warn.setText("Không tải được lịch sử ODO. Vui lòng nhập số km trên đồng hồ xe.")
                return
            if self._last_odo is not None and self._last_odo > ODO_MAX_KM:
                self.odo_spin.setValue(self._last_odo)
        self._check_odo(self.odo_spin.value())
        self._update_car_history_panel(bien_so)

    def _update_car_history_panel(self, bien_so):
        if not bien_so:
            self.hist_label.setText("Chưa chọn xe.")
            self.suggest_box.setText("")
            self.apply_suggest_btn.setEnabled(False)
            return

        try:
            summary = self.ctrl.car_history_summary(bien_so)
            vehicle = next((item for item in self._all_xe_opts if item["id"] == bien_so), {})
            debt = vehicle.get("cong_no", 0)
            orders = summary.get("orders", [])
            services = summary.get("services", [])
            if orders:
                last_o = orders[0]
                hist_txt = (
                    f"<b>Lần sửa gần nhất:</b><br/>"
                    f"• Ngày: {display(last_o.get('ngay_tiep_nhan'))}<br/>"
                    f"• ODO trước: {format_number(last_o.get('so_odo', 0))} km<br/>"
                    f"• Hạng mục đã làm: {', '.join(services[:3]) or 'Không có'}<br/>"
                    f"• Tổng số lần vào xưởng: {len(orders)} lần"
                )
            else:
                hist_txt = "<b>Chưa có lịch sử tại xưởng.</b>"
            if debt:
                hist_txt += f"<br/><b style='color:#991b1b'>Công nợ chủ xe {display(debt)} đ</b>"
            self.hist_label.setText(hist_txt)
        except Exception:
            self.hist_label.setText("Chưa có thông tin lịch sử xe.")

        # Tính toán gợi ý bảo dưỡng theo ODO hiện tại
        odo = self.odo_spin.value()
        valid = 0 < odo <= ODO_MAX_KM and (self._last_odo is None or odo >= self._last_odo)
        self._current_suggest = self._calc_maintenance_suggestion(odo) if valid else ""
        self.suggest_box.setText(f"<b>Gợi ý bảo dưỡng định kỳ</b><br/>{self._current_suggest}" if valid else "Nhập ODO hợp lệ để xem gợi ý bảo dưỡng.")
        self.apply_suggest_btn.setEnabled(bool(self._current_suggest))

    @staticmethod
    def _calc_maintenance_suggestion(odo):
        if odo <= 5000:
            return "Cấp 5.000 km: Thay dầu động cơ, siết ốc gầm, kiểm tra an toàn 20 điểm."
        elif odo <= 10000:
            return "Cấp 10.000 km: Thay dầu và lọc dầu, vệ sinh phanh 4 bánh, đảo lốp xe."
        elif odo <= 20000:
            return "Cấp 20.000 km: Thay lọc gió động cơ & điều hòa, vệ sinh họng hút, phanh."
        elif odo <= 40000:
            return "Cấp 40.000 km (Lớn): Thay bugi, dầu phanh, nước làm mát, dầu hộp số."
        else:
            milestone = ((odo // 10000) * 10000)
            return f"Mốc {format_number(milestone)} km: Kiểm tra hệ thống treo, thay dầu & lọc nhớt, kiểm tra má phanh."

    def _apply_suggest(self):
        if getattr(self, "_current_suggest", None):
            self._append_tag(self._current_suggest)

    def _check_odo(self, val):
        if not val and self._last_odo is not None:
            self.odo_warn.setText(f"Mốc đã ghi {display(self._last_odo)} km. Nhập số km trên đồng hồ xe.")
        elif self._last_odo is None:
            self.odo_warn.clear()
        elif val < self._last_odo:
            self.odo_warn.setText(
                f"⚠ ODO nhập ({display(val)} km) thấp hơn mốc đã ghi ({display(self._last_odo)} km). "
                "Hãy kiểm tra số km trên đồng hồ và lịch sử của xe."
            )
        else:
            self.odo_warn.setText(f"Mốc ODO đã ghi: {display(self._last_odo)} km")
        self._update_car_history_panel(self.plate_combo.currentData())

    def _append_tag(self, tag):
        cur = self.condition_edit.toPlainText().strip()
        sep = ", " if cur and not cur.endswith(",") else ""
        self.condition_edit.setPlainText(cur + sep + tag)

    def _submit(self):
        bien_so = self.plate_combo.currentData()
        if not bien_so:
            QMessageBox.warning(self, "Thiếu thông tin", "Vui lòng chọn xe.")
            return
        odo = self.odo_spin.value()
        condition = self.condition_edit.toPlainText().strip()
        meaningful = "".join(c for c in condition if c.strip())
        if len(meaningful) < 5:
            self.condition_warn.setText("⚠ Tình trạng cần ít nhất 5 ký tự có nghĩa.")
            return
        self.condition_warn.setText("")

        if odo <= 0 or odo > ODO_MAX_KM:
            self.odo_warn.setText(f"Nhập ODO từ 1 đến {format_number(ODO_MAX_KM)} km. Kiểm tra lịch sử nếu mốc đã ghi vượt giới hạn.")
            self.odo_spin.setFocus()
            return
        if self._last_odo is not None and odo < self._last_odo:
            self._check_odo(odo)
            self.odo_spin.setFocus()
            return

        fuel = self.fuel_combo.currentText()
        ext = self.exterior_edit.text().strip()
        due = self.hen_edit.dateTime().toPyDateTime() if self.hen_chk.isChecked() else None
        confirmations = {}
        try:
            inspection = {"driver": self.driver_edit.text(), "keys": self.keys_spin.value(),
                          "keep_parts": self.keep_parts.isChecked(), "signature": self.signature.png(),
                          "damage": [label for label,box in self.damages.items() if box.isChecked()],
                          "photos": load_evidence(self.photo_paths), "oil_service": self.oil_requested}
            while True:
                try:
                    if self.booking:
                        order_id = self.ctrl.tiep_nhan_tu_lich_hen(
                            self.booking["ma_lich_hen"], odo, condition, fuel_level=fuel, exterior=ext,
                            assets=self.assets_edit.text(), due_date=due, inspection=inspection, **confirmations)
                    else:
                        order_id = self.ctrl.receive(bien_so, odo, condition, fuel_level=fuel, exterior=ext,
                                                     assets=self.assets_edit.text(), due_date=due, inspection=inspection, **confirmations)
                    break
                except (XacNhanHenGan, XacNhanODOCao) as exc:
                    key = "confirmed" if isinstance(exc, XacNhanHenGan) else "odo_confirmed"
                    if key in confirmations or QMessageBox.question(self, "Xác nhận tiếp nhận", str(exc),
                            QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                        return
                    confirmations[key] = True
            self.result_order_id = order_id
            self.accept()
            if self.print_on_save.isChecked():
                run(self.parentWidget() or self, lambda: print_intake_record(self.parentWidget(), self.ctrl.detail(order_id)["order"]))
        except Exception as e:
            QMessageBox.critical(self, "Lỗi tiếp nhận", str(e))


# ---------------------------------------------------------------------------
# Phiếu sửa chữa chi tiết
# ---------------------------------------------------------------------------
class RepairPage(QWidget):
    def __init__(self, parent, ctrl, order_id, back=None):
        super().__init__(parent)
        self.ctrl, self.order_id = ctrl, order_id
        self.invoice_page = None
        self.setWindowTitle(f"Phiếu sửa chữa #{order_id}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)

        navigation = QHBoxLayout()
        button("← Quay lại danh sách", back or self.close, navigation)
        navigation.addStretch()
        button("Tải lại", self.refresh, navigation)
        layout.addLayout(navigation)

        heading = QHBoxLayout()
        self.title = QLabel()
        self.title.setObjectName("repairTitle")
        self.title.setTextFormat(Qt.PlainText)
        self.title.setWordWrap(True)
        heading.addWidget(self.title, 1)
        self.badge = QLabel()
        self.badge.setObjectName("repairBadge")
        heading.addWidget(self.badge, 0, Qt.AlignTop)
        layout.addLayout(heading)

        self.steps = []
        row = QHBoxLayout()
        row.setSpacing(3)
        for title in ("Tiếp nhận", "Báo giá", "Đang sửa", "Nghiệm thu", "Thanh toán", "Giao xe"):
            step = QLabel(title)
            step.setObjectName("repairStep")
            step.setAlignment(Qt.AlignCenter)
            step.setWordWrap(True)
            row.addWidget(step, 1)
            self.steps.append((step, title))
        layout.addLayout(row)

        info = QHBoxLayout()
        self.info = QLabel()
        self.info.setObjectName("repairInfo")
        self.info.setTextFormat(Qt.PlainText)
        self.info.setWordWrap(True)
        info.addWidget(self.info, 1)
        self.diagnosis_button = button("Ghi chẩn đoán", self.diagnosis, info)
        self.diagnosis_button.setToolTip("Ghi kết quả kiểm tra kỹ thuật trước khi duyệt báo giá")
        self.diagnosis_button.setMinimumWidth(self.diagnosis_button.sizeHint().width())
        layout.addLayout(info)
        self.wait_label = QLabel()
        self.wait_label.setObjectName("repairNotice")
        self.wait_label.setTextFormat(Qt.PlainText)
        self.wait_label.setWordWrap(True)
        layout.addWidget(self.wait_label)
        self.duplicate_notice = QLabel()
        self.duplicate_notice.setObjectName("repairNotice")
        self.duplicate_notice.setTextFormat(Qt.PlainText)
        self.duplicate_notice.setWordWrap(True)
        layout.addWidget(self.duplicate_notice)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("repairTabs")
        self.tabs.tabBar().setUsesScrollButtons(True)
        service_columns = [("name_label", "Dịch vụ"), ("so_luong", "SL"), ("ktv", "Kỹ thuật viên"),
                           ("tien_tinh", "Tiền công tính"), ("trang_thai_cong_viec", "Tiến độ"),
                           ("hours", "Giờ thực / chuẩn"), ("warranty", "Bảo hành")]
        self.services, bar = self.make_tab(self.tabs, "Dịch vụ && phân công", service_columns)
        self.add_service = button("Thêm dịch vụ", lambda: self.add_quote("service"), bar)
        self.remove_service = button("Bỏ dòng", lambda: self.remove_quote("service"), bar)
        self.assign_button = button("Phân công KTV", self.assign, bar)
        self.start_button = button("▶ Bắt đầu", lambda: self.task("start"), bar)
        self.complete_button = button("✔ Xong", lambda: self.task("complete"), bar)
        self.service_warranty = button("Bảo hành", lambda: self.warranty("service"), bar)
        service_page = self.tabs.widget(0)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setObjectName("repairProgress")
        self.progress_bar.setFixedHeight(19)
        service_page.layout().insertWidget(1, self.progress_bar)

        part_columns = [("name_label", "Phụ tùng"), ("so_luong_du_kien", "Dự kiến"),
                        ("don_gia_ban_du_kien", "Đơn giá"), ("thanh_tien_du_kien", "Thành tiền"),
                        ("so_luong_ton", "Tồn kho"), ("da_xuat", "Đã xuất ròng")]
        self.parts, bar = self.make_tab(self.tabs, "Báo giá phụ tùng", part_columns)
        self.add_part = button("Thêm phụ tùng", lambda: self.add_quote("part"), bar)
        self.remove_part = button("Bỏ dòng", lambda: self.remove_quote("part"), bar)
        self.issue_button = button("Xuất dòng đã chọn", self.issue, bar)
        self.issue_all_button = button("Xuất tất cả", self.issue_all, bar)

        used_columns = [("ten_phu_tung", "Phụ tùng"), ("so_luong_xuat", "Đã xuất"),
                        ("so_luong_da_tra", "Đã trả"), ("so_luong_thuc_dung", "Thực dùng"),
                        ("thanh_tien_thuc", "Tiền thực dùng"), ("warranty", "Bảo hành")]
        self.used, bar = self.make_tab(self.tabs, "Xuất kho && hoàn trả", used_columns)
        self.return_button = button("Hoàn trả dòng đã chọn", self.return_part, bar)
        self.part_warranty = button("Bảo hành", lambda: self.warranty("part"), bar)
        self.timeline, _ = self.make_tab(self.tabs, "Lịch sử", [
            ("thoi_diem", "Thời điểm"), ("ho_ten", "Người thao tác"),
            ("trang_thai_cu", "Trước"), ("trang_thai_moi", "Sau"), ("ghi_chu", "Ghi chú")])
        self.records, bar = self.make_tab(self.tabs, "Nghiệm thu && bàn giao",
            [("item", "Hồ sơ"), ("value", "Thông tin")])
        self.signature_button = button("Xem chữ ký", lambda: self.view_evidence(None), bar)
        self.evidence, bar = self.make_tab(self.tabs, "Bằng chứng", [
            ("ten_tep", "Tên tệp"), ("dinh_dang", "Định dạng"), ("dung_luong", "Dung lượng"),
            ("ho_ten", "Người lưu"), ("tao_luc", "Thời điểm")])
        button("Xem ảnh / lưu video", lambda: self.view_evidence(self.evidence.selected()["ma_bang_chung"]), bar)
        layout.addWidget(self.tabs, 1)

        summary = QFrame()
        summary.setObjectName("repairMoney")
        grid = QGridLayout(summary)
        grid.setContentsMargins(9, 7, 9, 7)
        self.money_labels = {}
        for col, (key, title) in enumerate((("labor", "Tiền công đã hoàn thành"), ("parts", "Phụ tùng thực dùng"),
                ("discount", "Giảm giá"), ("vat", "VAT"), ("total", "TỔNG PHẢI THU"))):
            name = QLabel(title)
            name.setObjectName("repairMoneyTitle")
            name.setAlignment(Qt.AlignRight)
            name.setWordWrap(True)
            value = QLabel()
            value.setAlignment(Qt.AlignRight)
            value.setObjectName("repairMoneyTotal" if key == "total" else "repairMoneyValue")
            self.money_labels[key] = name, value
            grid.addWidget(name, 0, col)
            grid.addWidget(value, 1, col)
            grid.setColumnStretch(col, 1)
        self.comparison = QLabel()
        self.comparison.setWordWrap(True)
        grid.addWidget(self.comparison, 2, 0, 1, 4)
        invoice_row = QHBoxLayout()
        invoice_row.addStretch()
        self.invoice_button = button("Hóa đơn", self.open_invoice, invoice_row)
        grid.addLayout(invoice_row, 2, 4)
        layout.addWidget(summary)

        actions = QHBoxLayout()
        self.cancel_button = button("Hủy phiếu", self.cancel_order, actions)
        self.cancel_button.setObjectName("repairCancel")
        actions.addStretch()
        self.more_button = QPushButton("Thêm hành động")
        self.menu = QMenu(self.more_button)
        self.more_button.setMenu(self.menu)
        actions.addWidget(self.more_button)
        actions.addStretch()
        self.primary = button("Gửi báo giá", lambda: self.primary_action(), actions, True)
        layout.addLayout(actions)
        self.services.itemSelectionChanged.connect(lambda: self.configure_actions(self.data["order"]["trang_thai_sua_chua"], self.data["invoice"]))
        self.refresh()

    @staticmethod
    def make_tab(tabs, title, columns):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        table = RepairTable(columns)
        layout.addWidget(table)
        tabs.addTab(widget, title)
        return table, bar

    def refresh(self):
        self.data = self.ctrl.detail(self.order_id)
        p = self.data["order"]
        state = p["trang_thai_sua_chua"]
        invoice = self.data["invoice"]
        self.title.setText(f"PSC #{self.order_id:05d} · {p['bien_so']}")
        self.badge.setText(display(state) + (" · Quá hạn" if p["qua_hen"] else ""))
        self.badge.setProperty("tone", "late" if p["qua_hen"] or state == P.DA_HUY else
                               "done" if state == P.DA_DONG else "active")
        self.badge.style().unpolish(self.badge)
        self.badge.style().polish(self.badge)
        self.info.setText(f"{p['ho_ten']} · {p['so_dien_thoai']} · ODO {display(p['so_odo'])} km · Nhận {display(p['ngay_tiep_nhan'])}\n"
            f"Hẹn giao {display(p['hen_hieu_luc'])} · {PRIORITIES[p['muc_uu_tien']]}\n"
            f"Yêu cầu {p['tinh_trang_ban_dau']} · Chẩn đoán {p['chan_doan_ky_thuat'] or 'chưa ghi'}")
        request = self.data["waiting"]
        self.wait_label.setVisible(bool(request and not request["ket_thuc_luc"]))
        if request and not request["ket_thuc_luc"]:
            available = all(r["con_can"] <= r["so_luong_ton"] for r in request["parts"])
            items = ", ".join(f"{r['ten_phu_tung']} ({r['so_luong_ton']}/{r['con_can']})" for r in request["parts"])
            receipts = ", ".join(map(str, request["phieu_nhap"])) or "chưa có"
            status = "Kho hiện đủ hàng" if available else "Kho đang thiếu hàng"
            self.wait_label.setText(f"{status} · Yêu cầu #{request['ma_yeu_cau']} · {items}\n"
                f"Chờ {format_number(request['gio_cho'], 1)} giờ · Dự kiến {display(request['hang_ve_du_kien'])} · Phiếu nhập {receipts}")

        rows = self.data["services"]
        duplicates = duplicate_services(rows)
        self.duplicate_notice.setVisible(bool(duplicates))
        self.duplicate_notice.setText("Dịch vụ trùng từ dữ liệu cũ: " + ", ".join(duplicates) if duplicates else "")
        labor = self.data["labor"]
        with QSignalBlocker(self.services):
            self.services.fill([{**r, "name_label": self.quote_name(r, "ten_dich_vu"),
                "tien_tinh": labor.get(r["ma_ctdv"]) if r["trang_thai_cong_viec"] == CV.HOAN_THANH or self.data["stop"] else None,
                "hours": self.work_hours(r), "warranty": self.warranty_label(r)} for r in rows])
        self.parts.fill([{**r, "name_label": self.quote_name(r, "ten_phu_tung")} for r in self.data["parts"]])
        self.used.fill([{**r, "warranty": self.warranty_label(r)} for r in self.data["used"]])
        self.timeline.fill(self.data["history"])
        self.evidence.fill(self.data["evidence"])
        self.fill_records()

        approved = [r for r in rows if r["da_duyet"]]
        done = sum(r["trang_thai_cong_viec"] == CV.HOAN_THANH for r in approved)
        total = len(approved)
        pct = round(done * 100 / total) if total else 0
        self.progress_bar.setValue(pct)
        self.progress_bar.setFormat(f"Tiến độ: {done}/{total} hạng mục hoàn thành ({pct}%)"
            if total else "Chưa có hạng mục dịch vụ được duyệt")
        self.show_steps(state, invoice)

        totals = financial_summary(self.data)
        self.actual_total = totals["labor"] + totals["parts"]
        self.money_labels["labor"][0].setText("Tiền công chốt" if self.data["stop"] else "Tiền công đã hoàn thành")
        self.money_labels["total"][0].setText("TỔNG PHẢI THU" if invoice else "TỔNG DỰ KIẾN")
        for key, (_, value) in self.money_labels.items():
            prefix = ("−" if key == "discount" else "+" if key == "vat" else "") if totals[key] else ""
            value.setText(f"{prefix}{display(totals[key])} đ")
        if any(r["da_duyet"] for r in rows + self.data["parts"]):
            diff = totals["difference"]
            sign = "+" if diff > 0 else "−" if diff < 0 else ""
            self.comparison.setText(f"So với báo giá duyệt {display(totals['approved'])} đ · Chênh lệch {sign}{display(abs(diff))} đ")
        else:
            quote = sum(r["thanh_tien"] for r in rows) + sum(r["thanh_tien_du_kien"] for r in self.data["parts"])
            self.comparison.setText(f"Báo giá chưa duyệt {display(quote)} đ" if quote else "Chưa có báo giá")
        self.configure_actions(state, invoice)

    @staticmethod
    def quote_name(row, field):
        label = row[field]
        if row.get("dong_trung_cu"):
            return label + " · dòng trùng cũ"
        if not row["da_duyet"]:
            return label + (" · Phát sinh chờ duyệt" if row["loai_hang_muc"] == "BO_SUNG" else " · Chờ duyệt")
        return label + (" · Phát sinh đã duyệt" if row["loai_hang_muc"] == "BO_SUNG" else "")

    @staticmethod
    def work_hours(row):
        actual = display(row["gio_thuc_te"])
        standard = row["gio_dinh_muc"]
        return f"{actual} / {display(standard * row['so_luong'] if standard is not None else None)}"

    @staticmethod
    def warranty_label(row):
        values = []
        if row["bao_hanh_thang"]:
            values.append(f"{row['bao_hanh_thang']} tháng")
        if row["bao_hanh_km"]:
            values.append(f"{display(row['bao_hanh_km'])} km")
        return " / ".join(values) or "—"

    def show_steps(self, state, invoice):
        if state in (P.DA_GIAO_CON_NO, P.DA_DONG):
            index = 5
        elif state == P.CHO_BAN_GIAO:
            index = 5
        elif invoice:
            index = 4
        elif state in (P.HOAN_THANH_KY_THUAT, P.DUNG_SUA_CHUA):
            index = 4
        elif state == P.DANG_SUA_CHUA and all(
                r["trang_thai_cong_viec"] == CV.HOAN_THANH for r in self.data["services"] if r["da_duyet"]):
            index = 3
        elif state in (P.DA_DUYET_BAO_GIA, P.DANG_SUA_CHUA, P.CHO_PHU_TUNG, P.CHO_DUYET_BO_SUNG):
            index = 2
        else:
            index = 1 if state == P.CHO_DUYET_BAO_GIA else 0
        for n, (widget, title) in enumerate(self.steps):
            done = state != P.DA_HUY and (n < index or state in (P.DA_DONG, P.DA_GIAO_CON_NO))
            if self.data["stop"] and n == 3:
                done = False
                title = "Dừng sửa"
            if state == P.DA_GIAO_CON_NO and n == 4:
                done = False
                title = "Còn nợ"
            current = n == index and state not in (P.DA_DONG, P.DA_HUY, P.DA_GIAO_CON_NO, P.KHACH_TU_CHOI)
            widget.setText(f"{'✓' if done else n+1} {title}")
            widget.setProperty("step", "done" if done else "current" if current else "later")
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def configure_actions(self, state, invoice):
        front = self.ctrl.allowed(V.TIEP_NHAN)
        tech = self.ctrl.allowed(V.KY_THUAT_VIEN)
        stock = self.ctrl.allowed(V.NHAN_VIEN_KHO)
        owner = self.ctrl.allowed(V.CHU_GARAGE)
        draft = state == P.CHO_BAO_GIA
        active = state in (P.DA_DUYET_BAO_GIA, P.DANG_SUA_CHUA)
        waiting = state == P.CHO_PHU_TUNG
        supplement = state == P.CHO_DUYET_BO_SUNG
        terminal = state in (P.DA_DONG, P.DA_HUY, P.DA_GIAO_CON_NO, P.KHACH_TU_CHOI)
        invoiceable = front and state in (P.HOAN_THANH_KY_THUAT, P.DUNG_SUA_CHUA) and not invoice
        approval = self.data["discount_approval"]
        handover = front and invoice and (state == P.CHO_BAN_GIAO or
            state in (P.HOAN_THANH_KY_THUAT, P.DUNG_SUA_CHUA) and self.data["debt_approval"])

        for widget in (self.add_service, self.add_part):
            widget.setVisible(front and draft)
        for widget in (self.remove_service, self.remove_part):
            widget.setVisible(front and (draft or supplement))
        self.assign_button.setVisible(front and (active or waiting))
        self.start_button.setVisible(tech and active)
        self.complete_button.setVisible(tech and active)
        for widget in (self.issue_button, self.issue_all_button):
            widget.setVisible(stock and (active or waiting))
        self.return_button.setVisible(stock and not invoice and
            (active or waiting or supplement or state == P.HOAN_THANH_KY_THUAT))
        self.service_warranty.setVisible(front and not terminal and not draft)
        self.part_warranty.setVisible(front and not terminal)
        self.diagnosis_button.setVisible((front or tech) and state in (P.CHO_BAO_GIA, P.CHO_DUYET_BAO_GIA))
        self.cancel_button.setVisible(front and state in (P.CHO_BAO_GIA, P.CHO_DUYET_BAO_GIA))
        draft_invoice = self.data["invoice_draft"]
        self.invoice_button.setVisible(front and bool(invoice or draft_invoice))
        if invoice:
            self.invoice_button.setText(f"Hóa đơn #{invoice['ma_hoa_don']}")
        elif draft_invoice:
            self.invoice_button.setText(f"Hóa đơn nháp #{draft_invoice['ma_hoa_don']}")
        self.signature_button.setEnabled(bool(self.data["handover"] and self.data["handover"]["co_chu_ky"]))

        selected = self.services.selectedItems()
        service = self.services.item(selected[0].row(), 0).data(Qt.UserRole) if selected else None
        for widget, expected, needs_assignee in (
            (self.assign_button, CV.CHO_THUC_HIEN, False), (self.start_button, CV.CHO_THUC_HIEN, True),
            (self.complete_button, CV.DANG_THUC_HIEN, True),
        ):
            reason = ""
            if service is None:
                reason = "Chọn một dòng dịch vụ trong bảng."
            elif not service["da_duyet"]:
                reason = "Dịch vụ cần được khách duyệt."
            elif service["trang_thai_cong_viec"] != expected:
                reason = "Dịch vụ chưa ở đúng bước cho thao tác này."
            elif needs_assignee and service["ma_ktv_thuc_hien"] is None:
                reason = "Cần phân công kỹ thuật viên trước."
            elif needs_assignee and not owner and service["ma_ktv_thuc_hien"] != self.ctrl.phien.ma_nv:
                reason = "Kỹ thuật viên được phân công mới cập nhật được dịch vụ này."
            widget.setEnabled(not reason)
            widget.setToolTip(reason)

        self.menu.clear()
        for visible, label, callback in (
            (front and draft, "Thêm gói bảo dưỡng (Combo)", self.add_maintenance_combo),
            (front and state in (P.CHO_BAO_GIA, P.CHO_DUYET_BAO_GIA, P.CHO_DUYET_BO_SUNG),
             "💾 Lưu phiên bản báo giá", self.save_quote_version_dialog),
            (True, "📜 Xem các phiên bản báo giá", self.view_quote_versions_dialog),
            (True, "📱 Gửi báo giá qua Zalo/SMS", self.send_quote_message),
            (front and (active or waiting or supplement), "+ Báo giá bổ sung (Phát sinh)", self.additional_quote),
            (front and state == P.CHO_DUYET_BAO_GIA, "Chỉnh lại báo giá", lambda: self.quote("edit")),
            (front and state in (P.CHO_BAO_GIA, P.CHO_DUYET_BAO_GIA), "Khách từ chối", self.customer_reject),
            (front and supplement, "Từ chối bổ sung", lambda: self.quote("reject_supplement")),
            ((tech or stock) and active, "Chờ phụ tùng", lambda: self.repair("wait")),
            (owner and (state == P.DANG_SUA_CHUA or waiting or supplement), "Dừng sửa & chốt phí", self.stop),
            (front and state in SCHEDULABLE and not invoice, "Hẹn giao xe", self.set_schedule),
            (invoiceable and self.actual_total > 0, "Đề nghị giảm giá", self.request_discount),
            (invoiceable and owner and approval and approval["trang_thai"] == "CHO_DUYET",
                "Duyệt giảm giá", self.approve_discount),
            (front and bool(invoice) and not terminal, "Gửi thông báo nhận xe", self.pickup_message),
            (True, "In phiếu tiếp nhận", self.print_intake),
            (True, "In báo giá", self.print_quote),
        ):
            if visible:
                self.menu.addAction(label, lambda checked=False, f=callback: run(self, f))

        self.primary_action = None
        options = (
            (handover, "Xác nhận giao xe & đóng phiếu" if state == P.CHO_BAN_GIAO else "Xác nhận giao xe", self.handover),
            (front and bool(invoice), f"Thu tiền / Xem hóa đơn #{self.data['invoice_id']}", self.open_invoice),
            (invoiceable, f"Chốt hóa đơn #{draft_invoice['ma_hoa_don']}" if draft_invoice else "Lập hóa đơn", self.invoice),
            (front and state == P.CHO_DUYET_BAO_GIA, "Xác nhận duyệt & bắt đầu sửa", lambda: self.quote("approve")),
            (front and supplement, "Xác nhận duyệt phát sinh", lambda: self.quote("approve")),
            (tech and waiting, "Tiếp tục sửa chữa", lambda: self.repair("resume")),
            (tech and active, "Nghiệm thu kỹ thuật", lambda: self.repair("finish")),
            (front and draft, "Gửi báo giá", lambda: self.quote("send")),
        )
        for enabled, label, callback in options:
            if enabled:
                self.primary.setText(label.replace("&", "&&"))
                self.primary_action = callback
                break
        self.primary.setVisible(self.primary_action is not None)
        reason = ""
        if self.primary_action and draft:
            if not self.data["order"]["chan_doan_ky_thuat"]:
                reason = "Cần ghi chẩn đoán trước khi gửi báo giá."
            elif not (self.data["services"] or self.data["parts"]):
                reason = "Cần thêm ít nhất một dịch vụ hoặc phụ tùng."
        elif self.primary_action and tech and active:
            if any(not row["da_duyet"] or row["trang_thai_cong_viec"] != CV.HOAN_THANH for row in self.data["services"]):
                reason = "Cần hoàn thành tất cả dịch vụ trước khi nghiệm thu."
            elif any(row["ma_ktv_thuc_hien"] == self.ctrl.phien.ma_nv for row in self.data["services"]):
                reason = "Cần chủ garage hoặc kỹ thuật viên khác nghiệm thu chéo."
        elif self.primary_action and tech and waiting:
            request = self.data["waiting"]
            if request and any(row["con_can"] > row["so_luong_ton"] for row in request["parts"]):
                reason = "Tồn kho chưa đủ phụ tùng đã yêu cầu."
        self.primary.setEnabled(not reason)
        self.primary.setToolTip(reason)

    def fill_records(self):
        rows = []
        def add(item, value):
            rows.append({"item": item, "value": value})

        inspection = self.data["inspection"]
        if inspection:
            add("Nghiệm thu", f"{inspection['nhan_vien']} · {display(inspection['nghiem_thu_luc'])}")
            for key, label in CHECKLIST + OPTIONAL_CHECKLIST + MAINTENANCE_CHECKS:
                if inspection[key] is None:
                    continue
                add(label, "Đã xác nhận" if inspection[key] else "Chưa xác nhận")
            if inspection["ghi_chu"]:
                add("Ghi chú nghiệm thu", inspection["ghi_chu"])
            if inspection["ly_do_tu_nghiem_thu"]:
                add("Lý do tự nghiệm thu", inspection["ly_do_tu_nghiem_thu"])
        stop = self.data["stop"]
        if stop:
            add("Chốt dừng sửa", f"{stop['nhan_vien']} · {display(stop['dung_luc'])}")
            add("Lý do dừng", stop["ly_do"])
        approval = self.data["debt_approval"]
        if approval:
            add("Duyệt giao còn nợ", f"{approval['nhan_vien']} · {display(approval['duyet_luc'])}")
            add("Lý do duyệt", approval["ly_do"])
        discount = self.data["discount_approval"]
        if discount:
            add("Đề nghị giảm giá", f"{display(discount['tien_giam'])} đ · VAT {display(discount['thue_suat'])}% · {discount['ly_do']}")
            add("Phê duyệt giảm giá", f"{discount['nguoi_duyet']} · {display(discount['duyet_luc'])}"
                if discount["trang_thai"] == "DA_DUYET" else "Chờ chủ garage duyệt")
        handover = self.data["handover"]
        if handover:
            add("Nhân viên giao xe", handover["nhan_vien"])
            add("Người nhận", handover["nguoi_nhan"])
            add("Thời điểm giao", handover["giao_luc"])
            add("ODO ra", display(handover["odo_ra"]))
            add("Chữ ký nhận xe", "Đã lưu" if handover["co_chu_ky"] else "Chưa ghi")
            if handover["bao_duong_tiep_ngay"]:
                add("Nhắc bảo dưỡng", f"{display(handover['bao_duong_tiep_odo'])} km hoặc {display(handover['bao_duong_tiep_ngay'])}")
        elif self.data["order"]["da_giao_theo_phien_ban_cu"]:
            add("Bàn giao", "Đã giao theo trạng thái của phiên bản cũ")
        elif self.data["order"]["dong_theo_phien_ban_cu"]:
            add("Bàn giao", "Phiếu đã đóng trước khi có hồ sơ giao xe")
        wait = self.data["waiting"]
        if wait:
            add("Yêu cầu nhập gần nhất", f"#{wait['ma_yeu_cau']} · {format_number(wait['gio_cho'], 1)} giờ chờ")
            add("Dự kiến hàng về", wait["hang_ve_du_kien"])
            add("Phiếu nhập liên quan", ", ".join(map(str, wait["phieu_nhap"])) or "Chưa có")
        self.records.fill(rows)

    def form(self, title, fields, submit, values=None, options=None, *, after=None, save_label=None):
        dialog = FormDialog(self, title, fields, submit, values, options)
        if save_label:
            dialog.buttons.button(QDialogButtonBox.Save).setText(save_label)
        if dialog.exec_() == QDialog.Accepted:
            self.refresh()
            if after:
                after(dialog.result_value)
        return dialog

    def diagnosis(self):
        self.form("Chẩn đoán kỹ thuật", [("text", "Kết quả kiểm tra", "memo", True)],
                  lambda d: self.ctrl.diagnosis(self.order_id, d["text"]), {"text": self.data["order"]["chan_doan_ky_thuat"]})

    def add_maintenance_combo(self):
        combos = [
            "Bảo dưỡng Cấp 1 (5.000 km)",
            "Bảo dưỡng Cấp 2 (10.000 km)",
            "Bảo dưỡng Cấp 3 (20.000 km)",
            "Bảo dưỡng Cấp 4 (40.000 km)",
        ]
        dialog = QInputDialog(self, Qt.Dialog | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)
        dialog.setWindowTitle("Chọn gói bảo dưỡng")
        dialog.setLabelText("Danh sách gói định kỳ")
        dialog.setComboBoxItems(combos)
        dialog.adjustSize()
        center_dialog(dialog)
        if dialog.exec_() != QDialog.Accepted:
            return
        choice = dialog.textValue()
        all_services = self.ctrl.options("dich_vu")
        keywords = {
            "Bảo dưỡng Cấp 1 (5.000 km)": ["dầu", "phanh"],
            "Bảo dưỡng Cấp 2 (10.000 km)": ["dầu", "lọc", "phanh"],
            "Bảo dưỡng Cấp 3 (20.000 km)": ["dầu", "lọc", "phanh", "gầm"],
            "Bảo dưỡng Cấp 4 (40.000 km)": ["dầu", "lọc", "phanh", "gầm", "nước làm mát"],
        }.get(choice, ["bảo dưỡng"])

        added = 0
        existing_ids = {r.get("ma_dich_vu") for r in self.data["services"]}
        for kw in keywords:
            for s in all_services:
                if kw.lower() in s["label"].lower() and s["id"] not in existing_ids:
                    try:
                        self.ctrl.add_quote(self.order_id, "service", s["id"], 1)
                        existing_ids.add(s["id"])
                        added += 1
                        break
                    except LoiNghiepVu as exc:
                        QMessageBox.warning(self, "Không thêm được hạng mục", str(exc))
                        break
        self.refresh()
        if added:
            QMessageBox.information(self, "Đã thêm gói", f"Đã thêm thành công {added} dịch vụ từ {choice}.")
        else:
            QMessageBox.information(self, "Gói dịch vụ", "Chưa có hạng mục phù hợp để thêm vào phiếu.")

    def issue_all(self):
        approved_parts = [p for p in self.data["parts"] if p.get("da_duyet")]
        if not approved_parts:
            QMessageBox.information(self, "Xuất kho", "Không có phụ tùng nào đã duyệt trong phiếu để xuất kho.")
            return
        part_count = len({part["ma_phu_tung"] for part in approved_parts})
        ret = QMessageBox.question(
            self, "Xuất kho toàn bộ",
            f"Xác nhận xuất phần còn thiếu của {part_count} loại phụ tùng đã duyệt?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes
        )
        if ret != QMessageBox.Yes:
            return
        count = self.ctrl.issue_all(self.order_id)
        self.refresh()
        result = f"Đã xuất kho phần còn thiếu của {count} loại phụ tùng." if count else "Các dòng phụ tùng đã được xuất đủ."
        QMessageBox.information(self, "Hoàn tất", result)

    def additional_quote(self):
        self.form("Báo giá bổ sung", [("kind", "Loại hạng mục", "kind", True)],
            lambda d: d["kind"], {"kind": "service"},
            {"kind": [{"id": "service", "label": "Dịch vụ"}, {"id": "part", "label": "Phụ tùng"}]},
            after=lambda kind: self.add_quote(kind, additional=True))

    def add_quote(self, kind, additional=False):
        option = "dich_vu" if kind == "service" else "phu_tung"
        target = "BO_SUNG" if additional else "BAO_GIA"

        def submit(d):
            if kind == "part":
                opts = self.ctrl.options("phu_tung")
                found = next((p for p in opts if p["id"] == d["item"]), None)
                if found and "so_luong_ton" in found and found["so_luong_ton"] is not None:
                    ton = found["so_luong_ton"]
                    if d["qty"] > ton:
                        QMessageBox.warning(
                            self, "Cảnh báo tồn kho",
                            f"Phụ tùng '{found['label']}' hiện chỉ còn tồn {ton} trong kho (yêu cầu {d['qty']}).\n"
                            f"Vẫn có thể lưu báo giá, nhưng cần tạo phiếu nhập vật tư trước khi xuất kho."
                        )
            candidates = ([r for r in self.data["services"] if r["ma_dich_vu"] == d["item"]] if kind == "service"
                          else [r for r in self.data["parts"] if r["ma_phu_tung"] == d["item"]
                                and r["loai_hang_muc"] == target and not r["da_duyet"]])
            if candidates:
                row = candidates[0]
                if len(candidates) != 1 or row["da_duyet"] or row["loai_hang_muc"] != target:
                    raise LoiNghiepVu("Dịch vụ đã có dòng duyệt hoặc nhiều dòng lịch sử. Không thể tăng số lượng.")
                price = row["don_gia_cong_thoi_diem" if kind == "service" else "don_gia_ban_du_kien"]
                confirm = QMessageBox.question(self, "Hạng mục đã có trong phiếu",
                    f"Hạng mục đã có trong phiếu (đơn giá {display(price)} đ). Bạn muốn tăng số lượng?",
                    QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
                if confirm != QMessageBox.Yes:
                    raise LoiNghiepVu("Chưa tăng số lượng. Bạn có thể chọn hạng mục khác.")
            self.ctrl.add_quote(self.order_id, kind, d["item"], d["qty"], merge=bool(candidates), additional=additional)

        self.form("Thêm hạng mục bổ sung chờ duyệt" if additional else "Thêm hạng mục báo giá",
            [("item", "Dịch vụ" if kind == "service" else "Phụ tùng", option, True), ("qty", "Số lượng", "int", True)],
            submit, {"qty": 1}, {option: self.ctrl.options(option)})

    def remove_quote(self, kind):
        row = (self.services if kind == "service" else self.parts).selected()
        self.ctrl.remove_quote(self.order_id, kind, row["ma_ctdv" if kind == "service" else "ma_ctbg"])
        self.refresh()

    def assign(self):
        line = self.services.selected()
        self.form("Phân công kỹ thuật viên", [("tech", "Kỹ thuật viên", "ktv", True)],
            lambda d: self.ctrl.task_action(self.order_id, line["ma_ctdv"], "assign", d["tech"]),
            {"tech": line["ma_ktv_thuc_hien"]}, {"ktv": self.ctrl.options("ktv")})

    def task(self, action):
        self.ctrl.task_action(self.order_id, self.services.selected()["ma_ctdv"], action)
        self.refresh()

    def quote(self, action):
        if action in ("approve", "cancel", "reject_supplement"):
            label = "Ghi nhận phản hồi của khách" if action == "approve" else "Lý do"
            self.form(label, [("note", label, "memo", True)], lambda d: self.ctrl.quote_action(self.order_id, action, d["note"]))
        else:
            self.ctrl.quote_action(self.order_id, action)
            self.refresh()

    def repair(self, action):
        if action == "wait":
            if waiting_form(self, self.ctrl, self.data).exec_() == QDialog.Accepted:
                self.refresh()
            return
        if action == "finish":
            if inspection_form(self, self.ctrl, self.data).exec_() == QDialog.Accepted:
                self.refresh()
            return
        self.ctrl.repair_action(self.order_id, action)
        self.refresh()

    def stop(self):
        if stop_form(self, self.ctrl, self.data).exec_() == QDialog.Accepted:
            self.refresh()

    def handover(self):
        if handover_form(self, self.ctrl, self.data).exec_() == QDialog.Accepted:
            self.refresh()

    def set_schedule(self):
        if schedule_form(self, self.ctrl, self.data).exec_() == QDialog.Accepted:
            self.refresh()

    def open_invoice(self):
        if self.data["invoice_id"] is None:
            self.invoice()
            return
        from views.finance_pages import InvoiceDialog
        if isinstance(self.parentWidget(), QStackedWidget):
            stack = self.parentWidget()
            if self.invoice_page is not None:
                stack.setCurrentWidget(self.invoice_page)
                return

            def back():
                self.refresh()
                stack.setCurrentWidget(self)
                self.close_invoice_page()

            invoice = InvoiceDialog(stack, self.ctrl, self.data["invoice_id"], back=back)
            self.invoice_page = invoice
            stack.addWidget(invoice)
            stack.setCurrentWidget(invoice)
        else:
            InvoiceDialog(self, self.ctrl, self.data["invoice_id"]).exec_()
            self.refresh()

    def close_invoice_page(self):
        if self.invoice_page is not None:
            stack = self.invoice_page.parentWidget()
            stack.removeWidget(self.invoice_page)
            self.invoice_page.deleteLater()
            self.invoice_page = None

    def warranty(self, kind):
        row = (self.services if kind == "service" else self.used).selected()
        line = row["ma_ctdv" if kind == "service" else "ma_ctpt"]
        self.form("Thời hạn bảo hành · 0 để bỏ mốc",
            [("bao_hanh_thang", "Số tháng", "int", False), ("bao_hanh_km", "Số km", "int", False)],
            lambda d: self.ctrl.warranty(self.order_id, kind, line, d["bao_hanh_thang"], d["bao_hanh_km"]), row)

    def view_evidence(self, key):
        view_attachment(self, self.ctrl.attachment(self.order_id, key))

    def pickup_message(self):
        row = self.data["order"]
        invoice = self.data["invoice"]
        subject = "đã được chốt dừng sửa" if self.data["stop"] else "đã hoàn tất sửa chữa"
        message = f"Chào anh/chị {row['ho_ten']}, xe {row['bien_so']} {subject} tại Garage. "
        message += f"Tổng chi phí {display(invoice['tong_thanh_toan'])} đ. "
        if row["trang_thai_sua_chua"] == P.CHO_BAN_GIAO or self.data["debt_approval"]:
            message += "Mời anh/chị đến nhận xe. Cảm ơn anh/chị!"
        else:
            message += "Vui lòng liên hệ Garage để thanh toán và xác nhận thời gian nhận xe."
        self.form("Nội dung thông báo nhận xe",
            [("message", "Tin nhắn", "memo", True)], lambda d: QApplication.clipboard().setText(d["message"]),
            {"message": message}, save_label="Sao chép")

    def issue(self):
        row = self.parts.selected()
        self.form("Xuất kho · " + row["ten_phu_tung"], [("qty", "Số lượng xuất", "int", True)],
            lambda d: self.ctrl.issue(self.order_id, row["ma_ctbg"], d["qty"]), {"qty": 1})

    def return_part(self):
        row = self.used.selected()
        self.form("Hoàn trả · " + row["ten_phu_tung"], [("qty", "Số lượng trả", "int", True), ("note", "Lý do", "memo", True)],
            lambda d: self.ctrl.return_part(self.order_id, row["ma_ctpt"], d["qty"], d["note"]), {"qty": 1})

    def invoice(self):
        approval = self.data["discount_approval"]
        draft = self.data["invoice_draft"]
        values = {"tax": draft["thue_suat"] if draft else self.ctrl.invoice_settings()["vat_mac_dinh"]}
        if approval and approval["trang_thai"] == "DA_DUYET" and approval["tien_hang"] == self.actual_total:
            values = {"discount": approval["tien_giam"], "tax": approval["thue_suat"]}
        title = f"Chốt hóa đơn #{draft['ma_hoa_don']}" if draft else "Lập hóa đơn"
        self.form(f"{title} · Tiền hàng {display(self.actual_total)} đ", [("discount", "Giảm giá (đ)", "money", True),
            ("tax", "Thuế suất VAT (%)", "percent", True)], lambda d: self.ctrl.invoice(self.order_id, d["discount"], d["tax"]),
            values, after=lambda _: self.open_invoice())

    def request_discount(self):
        settings = self.ctrl.invoice_settings()
        self.form(f"Đề nghị giảm giá · Ngưỡng {display(settings['nguong_giam_pct'])}%",
            [("amount", "Giảm giá đề nghị (đ)", "money", True), ("tax", "VAT (%)", "percent", True),
             ("note", "Lý do giảm giá", "memo", True)],
            lambda d: self.ctrl.request_discount(self.order_id, d["amount"], d["tax"], d["note"]),
            {"tax": settings["vat_mac_dinh"]})

    def approve_discount(self):
        row = self.data["discount_approval"]
        from errors import LoiNghiepVu

        def approve(data):
            if not data["confirmed"]:
                raise LoiNghiepVu("Cần xác nhận mức giảm trước khi duyệt.")
            self.ctrl.approve_discount(self.order_id, row["ma_duyet"])

        self.form(f"Duyệt giảm {display(row['tien_giam'])} đ · VAT {display(row['thue_suat'])}%",
            [("confirmed", f"Xác nhận đề nghị: {row['ly_do']}", "bool", True)],
            approve, {"confirmed": False})

    def print_intake(self):
        print_intake_record(self, self.data["order"])

    def print_quote(self):
        p = self.data["order"]
        content = f"<p>Phiếu sửa chữa #{self.order_id} · Biển số {escape(p['bien_so'])} · Khách hàng {escape(p['ho_ten'])}</p>"
        content += f"<p>Chẩn đoán: {escape(p['chan_doan_ky_thuat'] or '')}</p>"
        content += table_html([(k, l) for k, l in SERVICE_COLUMNS if k not in ("ktv", "trang_thai_cong_viec", "tien_tinh")], self.data["services"])
        content += "<br/>" + table_html([(k, l) for k, l in PART_COLUMNS if k not in ("so_luong_ton", "da_xuat")], self.data["parts"])
        quoted = sum(r["thanh_tien"] for r in self.data["services"]) + sum(r["thanh_tien_du_kien"] for r in self.data["parts"])
        content += f"<p>Báo giá {escape(display(quoted))} đ (chưa giảm giá / VAT)</p>"
        content += "<p>Khách hàng xác nhận ____________________</p>"
        print_preview(self, f"Báo giá sửa chữa #{self.order_id}", content)

    def cancel_order(self):
        note, ok = QInputDialog.getText(self, "Hủy phiếu sửa chữa", "Vui lòng nhập lý do hủy phiếu:")
        if not ok or not note.strip():
            return
        confirm = QMessageBox.warning(
            self, "Xác nhận hủy phiếu",
            f"Bạn có chắc chắn muốn hủy phiếu sửa chữa #{self.order_id}?\nThao tác này sẽ đóng phiếu và không thể hoàn tác.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if confirm == QMessageBox.Yes:
            self.ctrl.quote_action(self.order_id, "cancel", note.strip())
            self.refresh()

    def customer_reject(self):
        note, ok = QInputDialog.getText(self, "Khách từ chối báo giá", "Lý do khách không sửa chữa:")
        if not ok or not note.strip():
            return
        self.ctrl.quote_action(self.order_id, "customer_reject", note.strip())
        self.refresh()

    def save_quote_version_dialog(self):
        note, ok = QInputDialog.getText(self, "Lưu phiên bản báo giá", "Ghi chú phiên bản (ví dụ: Báo giá lần 1):")
        if not ok:
            return
        ver = self.ctrl.save_quote_version(self.order_id, note)
        QMessageBox.information(self, "Thành công", f"Đã lưu thành công Phiên bản báo giá v{ver}!")

    def view_quote_versions_dialog(self):
        versions = self.ctrl.quote_versions(self.order_id)
        if not versions:
            QMessageBox.information(self, "Lịch sử báo giá", "Chưa có phiên bản báo giá nào được lưu cho phiếu này.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Lịch sử các phiên bản báo giá - Phiếu #{self.order_id}")
        dlg.setMinimumSize(620, 360)
        v_layout = QVBoxLayout(dlg)
        table = DataTable([
            ("so_phien_ban", "Phiên bản"),
            ("tao_luc", "Thời điểm"),
            ("nguoi_tao", "Người lập"),
            ("tong_cong", "Tổng tiền"),
            ("ghi_chu", "Ghi chú"),
        ])
        table.fill([{
            **v,
            "so_phien_ban": f"v{v['so_phien_ban']}",
            "tong_cong": f"{format_number(v['tong_cong'])} đ"
        } for v in versions])
        v_layout.addWidget(table)
        btn = QPushButton("Đóng")
        btn.clicked.connect(dlg.accept)
        v_layout.addWidget(btn)
        dlg.exec_()

    def send_quote_message(self):
        p = self.data["order"]
        services = self.data["services"]
        parts = self.data["parts"]
        total = sum(r["thanh_tien"] for r in services) + sum(r["thanh_tien_du_kien"] for r in parts)
        doi_xe_str = f"({p['doi_xe']})" if p.get("doi_xe") else ""

        lines = [
            f"🚗 [GARAGE AUTO] BÁO GIÁ SỬA CHỮA / BẢO DƯỠNG",
            f"Phiếu sửa chữa: #{self.order_id}",
            f"Khách hàng: {p['ho_ten']} - SĐT: {p['so_dien_thoai']}",
            f"Xe: {p['bien_so']} {doi_xe_str}",
            "",
            "📋 CHI TIẾT HẠNG MỤC:"
        ]
        if services:
            lines.append("--- Dịch vụ / Tiền công ---")
            for idx, s in enumerate(services, 1):
                lines.append(f"{idx}. {s['ten_dich_vu']} (SL: {s['so_luong']}): {format_number(s['thanh_tien'])} đ")
        if parts:
            lines.append("--- Phụ tùng / Vật tư ---")
            for idx, pt in enumerate(parts, 1):
                lines.append(f"{idx}. {pt['ten_phu_tung']} (SL: {pt['so_luong_du_kien']}): {format_number(pt['thanh_tien_du_kien'])} đ")

        lines.extend([
            "",
            f"💰 TỔNG CỘNG BÁO GIÁ: {format_number(total)} đ",
            f"Hẹn giao dự kiến: {display(p.get('hen_hieu_luc') or p.get('hen_giao_luc'))}",
            "",
            "Quý khách vui lòng xác nhận để xưởng tiến hành thi công. Xin cảm ơn!"
        ])
        msg_text = "\n".join(lines)

        dlg = QDialog(self)
        dlg.setWindowTitle("Nội dung báo giá gửi Zalo / SMS")
        dlg.setMinimumSize(520, 380)
        ly = QVBoxLayout(dlg)
        txt = QTextEdit()
        txt.setPlainText(msg_text)
        txt.setReadOnly(True)
        ly.addWidget(txt)
        btn_row = QHBoxLayout()
        copy_btn = QPushButton("📋 Sao chép tin nhắn")
        def _copy():
            QApplication.clipboard().setText(msg_text)
            copy_btn.setText("✔ Đã sao chép!")
        copy_btn.clicked.connect(_copy)
        close_btn = QPushButton("Đóng")
        close_btn.clicked.connect(dlg.accept)
        btn_row.addWidget(copy_btn)
        btn_row.addWidget(close_btn)
        ly.addLayout(btn_row)
        dlg.exec_()
