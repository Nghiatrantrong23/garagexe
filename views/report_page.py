from decimal import Decimal
from pathlib import Path

from PyQt5.QtCore import QDate, QTimer, Qt
from PyQt5.QtWidgets import (QComboBox, QDateEdit, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QMessageBox, QPushButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget)

from formatting import format_number
from models.danh_muc import PRIORITIES
from models.trang_thai import VaiTro as V
from views.report_charts import DailyChart, ServiceChart, money
from views.report_exports import document_for, export_pdf, export_xlsx, preview_report
from views.report_widgets import MetricCard, ReportPanel
from views.widgets import FormDialog, button, display, run


PERIOD_METRICS = (
    ("invoiced", "Tổng hóa đơn", "daily"),
    ("received", "Thực thu", "daily"),
    ("intakes", "Lượt xe tiếp nhận", "intakes"),
    ("average_invoice", "Hóa đơn trung bình", "daily"),
    ("gross_profit", "Lợi nhuận gộp", "margins"),
)
CURRENT_METRICS = (
    ("active", "Xe đang xử lý", "active"),
    ("ready", "Xe chờ giao", "ready"),
    ("waiting", "Phiếu chờ phụ tùng", "waiting"),
    ("debt", "Tổng công nợ hiện tại", "debt"),
    ("low_stock", "Phụ tùng dưới mức tối thiểu", "low"),
)
MONEY_METRICS = {"invoiced", "received", "average_invoice", "gross_profit", "debt"}


def percent(value):
    return f"{format_number(value, 1)}%"


def comparison(value, previous):
    if value is None or previous is None:
        return "—"
    if previous == 0:
        return "—"
    change = (Decimal(value) - Decimal(previous)) * 100 / abs(Decimal(previous))
    sign = "▲ " if change > 0 else "▼ " if change < 0 else ""
    return f"{sign}{percent(abs(change))} so với kỳ trước"


def period_label(period):
    return f"{display(period[0])} – {display(period[1])}"


class ReportPage(QWidget):
    def __init__(self, ctrl, navigate=None):
        super().__init__()
        self.ctrl = ctrl
        self.navigate = navigate
        self.loaded = None
        self.data = None
        self.today = QDate(self.ctrl.report_day())
        self.panels = {}
        self.cards = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(300)
        self.timer.timeout.connect(lambda: run(self, self.refresh))
        self.build_filters(layout)
        self.tabs = QTabWidget()
        self.tabs.setUsesScrollButtons(True)
        self.tabs.addTab(self.build_overview(), "Tổng quan")
        self.build_tables()
        self.groups = {}
        self.group_panels("Hiệu suất & tiền công", ("services", "technicians", "performance"))
        self.group_panels("Xe trong xưởng", ("workshop", "overdue", "intakes"))
        layout.addWidget(self.tabs, 1)
        self.mark_period()

    def build_filters(self, layout):
        shortcuts = QHBoxLayout()
        shortcuts.addWidget(QLabel("Chọn nhanh"))
        self.presets = {}
        for key in ("Hôm nay", "7 ngày", "Tháng này", "Tháng trước", "Quý này"):
            preset = QPushButton(key)
            preset.setObjectName("reportPreset")
            preset.setCheckable(True)
            preset.clicked.connect(lambda _, k=key: self.apply_preset(k))
            shortcuts.addWidget(preset)
            self.presets[key] = preset
        shortcuts.addStretch()
        button("Cấu hình VAT && giảm giá", self.invoice_settings, shortcuts)
        button("Đơn giá giờ thợ", self.labor_settings, shortcuts)
        layout.addLayout(shortcuts)
        row = QHBoxLayout()
        self.start = QDateEdit(self.today.addDays(1 - self.today.day()))
        self.end = QDateEdit(self.today)
        for text, widget in (("Từ ngày", self.start), ("Đến ngày", self.end)):
            row.addWidget(QLabel(text))
            widget.setCalendarPopup(True)
            widget.setDisplayFormat("dd/MM/yyyy")
            widget.dateChanged.connect(self.mark_period)
            row.addWidget(widget)
        button("Xem báo cáo", self.refresh, row, True)
        button("Tải lại", self.refresh, row)
        row.addStretch()
        self.export_buttons = [
            button("Excel", lambda: self.export("xlsx"), row),
            button("PDF", lambda: self.export("pdf"), row),
            button("In", lambda: self.export("print"), row),
        ]
        layout.addLayout(row)
        compare_row = QHBoxLayout()
        compare_row.addWidget(QLabel("So sánh"))
        self.compare_mode = QComboBox()
        self.compare_mode.addItems(["Kỳ liền trước", "Cùng kỳ tháng trước"])
        self.compare_mode.currentIndexChanged.connect(lambda: run(self, self.refresh))
        compare_row.addWidget(self.compare_mode)
        compare_row.addStretch()
        layout.addLayout(compare_row)
        self.period = QLabel()
        self.period.setObjectName("reportPeriod")
        self.period.setWordWrap(True)
        layout.addWidget(self.period)
        self.message = QLabel()
        self.message.setObjectName("reportMessage")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)

    def selected_period(self):
        return self.start.date().toPyDate(), self.end.date().toPyDate()

    def preset_dates(self, key):
        today = self.today
        month = QDate(today.year(), today.month(), 1)
        first_quarter_month = 1 + ((today.month() - 1) // 3) * 3
        periods = {
            "Hôm nay": (today, today), "7 ngày": (today.addDays(-6), today),
            "Tháng này": (month, today), "Tháng trước": (month.addMonths(-1), month.addDays(-1)),
            "Quý này": (QDate(today.year(), first_quarter_month, 1), today),
        }
        return periods[key]

    def apply_preset(self, key):
        self.today = QDate(self.ctrl.report_day())
        start, end = self.preset_dates(key)
        for widget, value in ((self.start, start), (self.end, end)):
            widget.blockSignals(True)
            widget.setDate(value)
            widget.blockSignals(False)
        self.mark_period()

    def mark_period(self, *_):
        selected = self.selected_period()
        for key, preset in self.presets.items():
            preset.setChecked((self.start.date(), self.end.date()) == self.preset_dates(key))
        self.timer.stop()
        valid = selected[0] <= selected[1]
        pending = selected != self.loaded or not self.data
        if not valid:
            self.set_message("Ngày đến phải bằng hoặc sau ngày bắt đầu.")
        elif pending:
            self.set_message(f"Đang cập nhật kỳ {period_label(selected)}…")
            self.timer.start()
        else:
            self.set_message("")
        self.enable_exports(valid and not pending)

    def set_message(self, value):
        self.message.setText(value)
        self.message.setVisible(bool(value))

    def enable_exports(self, enabled):
        for widget in self.export_buttons:
            widget.setEnabled(enabled)

    def build_overview(self):
        page = QWidget()
        page.setObjectName("reportOverview")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(6, 7, 6, 7)
        layout.setSpacing(8)
        self.metric_group(layout, "Trong kỳ đã chọn", PERIOD_METRICS)
        self.cards["received"].setToolTip("Thực thu theo ngày nhận tiền và có thể gồm hóa đơn lập ở kỳ trước. Bấm để xem theo ngày.")
        self.cards["invoiced"].setToolTip("Tổng hóa đơn theo ngày lập, gồm phần còn nợ. Bấm để xem theo ngày.")
        self.metric_group(layout, "Tại thời điểm hiện tại · độc lập với kỳ lọc", CURRENT_METRICS)
        alerts = QHBoxLayout()
        self.low_alert = self.alert_card("Xem tồn kho", "low", alerts)
        self.late_alert = self.alert_card("Xem xe quá hạn", "overdue", alerts)
        layout.addLayout(alerts)
        charts = QHBoxLayout()
        self.daily_chart = DailyChart()
        self.service_chart = ServiceChart()
        charts.addWidget(self.chart_card("Tổng hóa đơn và thực thu (đ)", self.daily_chart), 3)
        charts.addWidget(self.chart_card("Top 5 dịch vụ theo tiền công", self.service_chart), 2)
        layout.addLayout(charts)
        layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        return scroll

    def metric_group(self, layout, title, specs):
        heading = QLabel(title)
        heading.setObjectName("reportGroup")
        layout.addWidget(heading)
        row = QHBoxLayout()
        row.setSpacing(7)
        for key, label, destination in specs:
            card = MetricCard(label, self, lambda name=destination: self.open_detail(name))
            self.cards[key] = card
            row.addWidget(card, 1)
        if specs is PERIOD_METRICS:
            self.cards["invoiced"].setToolTip("Tỷ lệ và số còn nợ tính riêng trên hóa đơn lập trong kỳ, gồm mọi lần thu cho các hóa đơn đó.")
            self.cards["received"].setToolTip("Tổng các khoản nhận theo ngày thu, gồm cả hóa đơn lập ở kỳ khác.")
        layout.addLayout(row)

    def alert_card(self, title, key, layout):
        box = QFrame()
        box.setObjectName("reportAlert")
        row = QHBoxLayout(box)
        row.setContentsMargins(9, 5, 9, 5)
        label = QLabel()
        label.setTextFormat(Qt.PlainText)
        label.setWordWrap(True)
        row.addWidget(label, 1)
        button(title, lambda: self.open_detail(key), row)
        layout.addWidget(box, 1)
        return label

    @staticmethod
    def chart_card(title, chart):
        box = QFrame()
        box.setObjectName("chartCard")
        layout = QVBoxLayout(box)
        label = QLabel(title)
        label.setObjectName("reportGroup")
        label.setWordWrap(True)
        layout.addWidget(label)
        layout.addWidget(chart)
        return box

    def panel(self, key, name, columns, empty, money_keys=(), totals=()):
        panel = ReportPanel(columns, empty, money_keys, totals)
        date_basis = {"daily": "Ngày lập hóa đơn và ngày thu tiền", "intakes": "Ngày tiếp nhận",
                      "performance": "Ngày hoàn thành công việc", "debts": "Công nợ hiện tại · tuổi nợ từ ngày lập hóa đơn",
                      "low": "Tồn kho hiện tại", "overdue": "Giờ hẹn tại thời điểm tải",
                      "stock": "Ngày biến động kho · lãi phụ tùng theo ngày lập hóa đơn, trước phân bổ giảm giá và VAT",
                      "cash": "Khoản thu theo ngày thu · giá trị trước VAT theo ngày lập hóa đơn",
                      "workshop": "Xe đang ở xưởng tại thời điểm tải", "lifecycle": "Theo ngày tiếp nhận"}
        basis = QLabel(date_basis.get(key, "Ngày lập hóa đơn"))
        basis.setWordWrap(True)
        panel.layout().insertWidget(0, basis)
        self.panels[key] = (name, panel)
        self.tabs.addTab(panel, name)
        return panel

    def group_panels(self, title, keys):
        group = QTabWidget()
        first = self.tabs.indexOf(self.panels[keys[0]][1])
        for key in keys:
            name, panel = self.panels[key]
            self.tabs.removeTab(self.tabs.indexOf(panel))
            group.addTab(panel, "Đang ở xưởng" if key == "workshop" else name)
            self.groups[key] = group
        self.tabs.insertTab(first, group, title.replace("&", "&&"))

    def build_tables(self):
        self.panel("daily", "Theo ngày",
            [("ngay", "Ngày"), ("so_hoa_don", "Số hóa đơn"), ("tien_hoa_don", "Tổng hóa đơn"),
             ("so_lan_thu", "Số lần thu"), ("da_thu", "Thực thu")],
            "Chưa có hóa đơn hoặc khoản thu trong kỳ.", ("tien_hoa_don", "da_thu"),
            [("so_hoa_don", "Hóa đơn"), ("tien_hoa_don", "Tổng hóa đơn"),
             ("so_lan_thu", "Lần thu"), ("da_thu", "Thực thu")])
        cash = self.panel("cash", "Thu tiền & VAT", [
            ("ngay", "Ngày"), ("tien_mat", "Tiền mặt"), ("chuyen_khoan", "Chuyển khoản"), ("the", "Thẻ"),
            ("tien_hang", "Tiền hàng"), ("giam", "Giảm giá"), ("taxable", "Chịu VAT > 0%"),
            ("no_vat", "VAT 0%"), ("vat", "Tiền VAT")],
            "Chưa có hóa đơn hoặc khoản thu trong kỳ.", ("tien_mat", "chuyen_khoan", "the", "tien_hang", "giam", "taxable", "no_vat", "vat"))
        button("Đối chiếu tiền mặt", self.reconcile_cash, cash.toolbar)
        debts = self.panel("debts", "Công nợ", [("ho_ten", "Khách hàng"), ("bien_so", "Biển số"),
            ("ma_hoa_don", "Hóa đơn"), ("ngay_lap_hd", "Ngày lập"), ("han_tra", "Hẹn trả"),
            ("tuoi_no", "Ngày nợ"), ("aging", "Nhóm tuổi nợ"), ("so_con_no", "Còn nợ")],
            "Không có hóa đơn còn nợ.", ("so_con_no",), [("so_con_no", "Còn nợ")])
        button("Mở hóa đơn", self.open_debt_invoice, debts.toolbar)
        debts.table.doubleClicked.connect(lambda _: run(self, self.open_debt_invoice))
        self.panel("stock", "Nhập – Xuất – Tồn", [("ten_phu_tung", "Phụ tùng"), ("ton_dau", "Đầu kỳ"),
            ("nhap", "Nhập"), ("xuat", "Xuất"), ("hoan", "Hoàn"), ("dieu_chinh", "Điều chỉnh"),
            ("ton_cuoi", "Cuối kỳ"), ("cuoi_co_bien_dong", "Biến động gần nhất"), ("slow", "Tồn chậm"),
            ("doanh_thu", "Bán phụ tùng"), ("lai", "Lãi phụ tùng")], "Chưa có danh mục phụ tùng.", ("doanh_thu", "lai"))
        workshop = self.panel("workshop", "Xe trong xưởng", [("ma_psc", "Phiếu"), ("bien_so", "Biển số"),
            ("ho_ten", "Khách hàng"), ("ngay_tiep_nhan", "Tiếp nhận"), ("hen_hieu_luc", "Hẹn giao"),
            ("trang_thai_sua_chua", "Trạng thái"), ("queue_label", "Cần xử lý")], "Không có xe trong xưởng.")
        self.workshop_filter = QComboBox()
        self.workshop_filters = {None:"Tất cả", "qua_hen":"Quá hạn", "waiting":"Chờ phụ tùng", "pending_approval":"Chờ duyệt >24 giờ",
                                 "pending_invoice":"Chờ lập/chốt hóa đơn", "ready":"Chờ giao"}
        for key,label in self.workshop_filters.items():
            self.workshop_filter.addItem(label,key)
        workshop.toolbar.addWidget(self.workshop_filter)
        self.workshop_filter.currentIndexChanged.connect(self.refresh_workshop)
        self.panel("lifecycle", "Chỉ số quản trị", [("name", "Chỉ số"), ("value", "Kết quả")], "Chưa có dữ liệu.")
        labor_columns = [("so_dong", "Số lần tính công"), ("so_phieu", "Số phiếu"), ("tien_cong", "Tiền công")]
        self.panel("services", "Tiền công theo dịch vụ", [("ten_dich_vu", "Dịch vụ"), *labor_columns],
            "Chưa có dịch vụ tính tiền trong kỳ.", ("tien_cong",), [("tien_cong", "Tiền công")])
        self.panel("technicians", "Tiền công theo KTV", [("ky_thuat_vien", "Kỹ thuật viên"), *labor_columns],
            "Chưa có dòng công để tổng hợp theo kỹ thuật viên.", ("tien_cong",), [("tien_cong", "Tiền công")])
        performance = self.panel("performance", "Giờ làm theo KTV", [
            ("ky_thuat_vien", "Kỹ thuật viên"), ("so_viec", "Việc đã bấm giờ"),
            ("co_dinh_muc", "Việc có giờ định mức"), ("gio_thuc_te", "Tổng giờ thực"),
            ("gio_so_sanh", "Giờ thực có định mức"), ("gio_dinh_muc", "Giờ định mức"), ("efficiency", "Hiệu suất")],
            "Chưa có công việc hoàn thành với đủ mốc bấm giờ.")
        note = QLabel("Theo ngày hoàn thành · Giờ thực đã trừ thời gian chờ kho.")
        note.setWordWrap(True)
        performance.layout().insertWidget(1, note)
        self.panel("low", "Cảnh báo tồn kho", [("ten_phu_tung", "Phụ tùng"), ("don_vi_tinh", "Đơn vị"),
            ("so_luong_ton", "Tồn hiện tại"), ("muc_ton_toi_thieu", "Tồn tối thiểu"), ("shortage", "Thiếu")],
            "Tồn kho đang đạt mức tối thiểu.")
        self.panel("overdue", "Hẹn giao quá hạn", [("ma_psc", "Phiếu sửa chữa"), ("bien_so", "Biển số"),
            ("ho_ten", "Khách hàng"), ("so_dien_thoai", "Điện thoại"), ("ktv", "KTV phụ trách"),
            ("hen_goc", "Hẹn gốc"), ("hen_giao_luc", "Hẹn sau bù chờ kho"), ("tre", "Quá hạn bao lâu"),
            ("priority", "Mức ưu tiên"), ("ly_do", "Lý do chưa giao"),
            ("trang_thai_sua_chua", "Trạng thái")], "Chưa có xe nào quá hạn giao.")
        self.panel("intakes", "Xe tiếp nhận", [("ma_phieu_tn", "Phiếu tiếp nhận"), ("ma_psc", "Phiếu sửa chữa"),
            ("ngay_tiep_nhan", "Giờ tiếp nhận"), ("bien_so", "Biển số"), ("ho_ten", "Khách hàng"),
            ("so_odo", "ODO (km)"), ("trang_thai_sua_chua", "Trạng thái")], "Chưa có lượt xe tiếp nhận trong kỳ.")
        margin = self.panel("margins", "Lợi nhuận gộp", [("ma_hoa_don", "Hóa đơn"), ("bien_so", "Biển số"),
            ("ngay_lap_hd", "Ngày lập"), ("doanh_thu_thuan", "Doanh thu thuần"),
            ("gia_von_phu_tung", "Giá vốn phụ tùng"), ("chi_phi_cong", "Chi phí công"),
            ("loi_nhuan", "Lợi nhuận gộp"), ("coverage", "Dữ liệu chi phí"),
            ("nguoi_ghi_chi_phi", "Người ghi"), ("ghi_chu_chi_phi_cong", "Căn cứ")],
            "Chưa có hóa đơn trong kỳ.", ("doanh_thu_thuan", "gia_von_phu_tung", "chi_phi_cong", "loi_nhuan"),
            [("doanh_thu_thuan", "Doanh thu sau giảm, chưa VAT"), ("loi_nhuan", "Lợi nhuận gộp")])
        button("Ghi chi phí công", self.labor_cost, margin.toolbar)
        margin_note = QLabel("Lợi nhuận gộp = doanh thu sau giảm, chưa VAT − giá vốn phụ tùng thực dùng − chi phí công thực tế.")
        margin_note.setWordWrap(True)
        margin.layout().insertWidget(1, margin_note)

    def refresh(self):
        self.timer.stop()
        selected = self.selected_period()
        if selected[0] > selected[1]:
            self.set_message("Ngày đến phải bằng hoặc sau ngày bắt đầu.")
            self.enable_exports(False)
            return
        try:
            same_month = self.compare_mode.currentIndex() == 1
            compare_period = tuple(QDate(day).addMonths(-1).toPyDate() for day in selected) if same_month else None
            data = self.ctrl.report(*selected, comparison_period=compare_period)
        except Exception:
            self.enable_exports(False)
            self.set_message("Chưa cập nhật được dữ liệu. Bấm Xem báo cáo để thử lại.")
            raise
        self.data, self.loaded = data, selected
        self.loaded_at = data["clock"]["as_of"]
        self.today = QDate(self.loaded_at.date())
        previous = data["previous_period"]
        compare_title = "Cùng kỳ tháng trước" if same_month else "Kỳ liền trước (cùng số ngày)"
        compare_note = f"{compare_title} {period_label(previous)}" if previous else "Kỳ trước vượt phạm vi ngày"
        self.period.setText(f"Đang xem {period_label(selected)} · {compare_note}\n"
                            f"Ngày ghi sổ theo {data['clock']['zone']} · Cập nhật lúc {self.loaded_at:%H:%M}")
        self.mark_period()
        self.update_overview()
        data["low"] = [{**r, "shortage": r["muc_ton_toi_thieu"] - r["so_luong_ton"]} for r in data["low"]]
        data["overdue"] = [{**r, "priority": PRIORITIES[r["muc_uu_tien"]],
            "tre": f"{r['tre_giay']//3600} giờ {(r['tre_giay']//60)%60} phút"} for r in data["overdue"]]
        data["margins"] = [{**r, "coverage": self.coverage(r)} for r in data["margins"]]
        data["debts"] = [{**r, "aging": "0–30" if r["tuoi_no"] <= 30 else "31–60" if r["tuoi_no"] <= 60 else ">60"}
                         for r in data["debts"]]
        data["stock"] = [{**r, "slow": "Chưa có biến động" if r["so_luong_ton"] and not r["cuoi_co_bien_dong"] else
            "≥90 ngày" if r["so_luong_ton"] and (self.loaded_at.date()-r["cuoi_co_bien_dong"].date()).days >= 90 else "—"}
                         for r in data["stock"]]
        data["performance"] = [{**r, "efficiency": percent(r["gio_dinh_muc"]*100/r["gio_so_sanh"]) if r["gio_so_sanh"] else "—"}
                               for r in data["performance"]]
        data["workshop"] = [{**r, "queue_label": ", ".join(label for key,label in self.workshop_filters.items() if key and r[key]) or "—"}
                            for r in data["workshop"]]
        metrics = data["lifecycle"]
        data["lifecycle"] = [{"name":"Tỷ lệ từ chối báo giá", "value":percent(Decimal(metrics["refusals"])*100/metrics["decisions"])
                         if metrics["decisions"] else "—"},
            {"name":"Giờ chờ khách phản hồi trung bình", "value":display(metrics["decision_hours"])},
            {"name":"Giờ xe nằm xưởng trung bình (đã giao)", "value":display(metrics["workshop_hours"])}]
        for key, (label, panel) in self.panels.items():
            panel.fill(data[key])
            if key in ("low", "overdue"):
                group = self.groups.get(key, self.tabs)
                group.setTabText(group.indexOf(panel), f"{label} ({len(data[key])})")
        self.refresh_workshop()

    def refresh_workshop(self, *_):
        if self.data:
            key = self.workshop_filter.currentData()
            self.panels["workshop"][1].fill([row for row in self.data["workshop"] if key is None or row[key]])

    def update_overview(self):
        summary, previous = self.data["summary"], self.data["previous"]
        for key, _, _ in PERIOD_METRICS:
            value = summary[key]
            detail = comparison(value, previous[key])
            if key == "invoiced":
                if summary["invoiced"] > 0:
                    ratio = summary["cohort_paid"] * 100 / summary["invoiced"]
                    detail = f"Đã thu {percent(ratio)} · Còn {money(summary['cohort_debt'])}\n{detail}"
                else:
                    detail = "Chưa có giá trị hóa đơn\n" + detail
            elif key == "received":
                detail = "Theo ngày thu tiền\n" + detail
            elif key == "average_invoice":
                detail = f"{summary['invoice_count']} hóa đơn trong kỳ\n{detail}"
            elif key == "gross_profit":
                if not summary["invoice_count"]:
                    detail = "Chưa có hóa đơn trong kỳ"
                elif value is None:
                    detail = f"Đủ chi phí {summary['gross_ready']}/{summary['invoice_count']} hóa đơn"
                else:
                    hint = "Tạm tính" if summary["gross_estimated"] else "Sau giá vốn và chi phí công"
                    detail = hint + "\n" + detail
            if key == "gross_profit" and value is None and summary["gross_estimated"]:
                detail += " · có chi phí công tạm tính"
            self.cards[key].update_value(money(value).replace(" đ", "\u00a0đ") if key in MONEY_METRICS else display(Decimal(value)), detail)
        hints = {"active": "Đang ở xưởng", "ready": "Đã đủ điều kiện bàn giao",
                 "waiting": "Cần bổ sung phụ tùng", "debt": "Tất cả hóa đơn còn nợ",
                 "low_stock": "Phụ tùng dưới mức tối thiểu"}
        for key, _, _ in CURRENT_METRICS:
            value = summary[key]
            tone = "danger" if key == "low_stock" and value else "warning" if key == "debt" and value else "normal"
            self.cards[key].update_value(money(value).replace(" đ", "\u00a0đ") if key in MONEY_METRICS else display(Decimal(value)), hints[key], tone)
        low = self.data["low"]
        overdue = self.data["overdue"]
        self.low_alert.setText(f"{len(low)} loại tồn thấp · {low[0]['ten_phu_tung']}" if low else "Tồn kho đạt ngưỡng")
        self.late_alert.setText(f"{len(overdue)} xe quá hạn · " + ", ".join(dict.fromkeys(r["bien_so"] for r in overdue))
                                if overdue else "Chưa có xe nào quá hạn giao")
        self.daily_chart.set_series(self.data["daily"], *self.loaded)
        self.service_chart.set_rows(self.data["services"])

    @staticmethod
    def coverage(row):
        gaps = []
        if row["gia_von_phu_tung"] is None:
            gaps.append("giá vốn")
        if row["chi_phi_cong"] is None:
            gaps.append("chi phí công")
        if gaps:
            return "Thiếu " + ", ".join(gaps) + (" · công tạm tính" if row["tam_tinh"] else "")
        return "Tạm tính" if row["tam_tinh"] else "Đủ chi phí"

    def open_detail(self, key):
        if key in self.panels:
            panel = self.panels[key][1]
            panel.column.setCurrentIndex(0)
            panel.search.clear()
            group = self.groups.get(key)
            if group:
                self.tabs.setCurrentWidget(group)
                group.setCurrentWidget(panel)
            else:
                self.tabs.setCurrentWidget(panel)
        elif self.navigate:
            self.navigate(key)

    def open_debt_invoice(self):
        from views.finance_pages import InvoiceDialog
        invoice = self.panels["debts"][1].table.selected()["ma_hoa_don"]
        InvoiceDialog(self, self.ctrl, invoice).exec_()
        self.refresh()

    def reconcile_cash(self):
        row = self.panels["cash"][1].table.selected()
        form = FormDialog(self, f"Đối chiếu tiền thu {display(row['ngay'])}", [
            ("counted", "Tiền thu kiểm đếm (đ)", "money", True)], lambda d: d["counted"], {"counted": row["tien_mat"]})
        if form.exec_() == QDialog.Accepted:
            actual, diff = self.ctrl.reconcile_cash(row["ngay"],form.result_value)
            self.set_message(f"Đã ghi đối chiếu · Tiền mặt ghi sổ {display(actual)} đ · Chênh lệch {display(diff)} đ")

    def invoice_settings(self):
        FormDialog(self, "Cấu hình hóa đơn", [
            ("vat_mac_dinh", "VAT mặc định (%)", "percent", True),
            ("nguong_giam_pct", "Mức giảm tối đa trước khi cần duyệt (%)", "percent", True)],
            lambda d: self.ctrl.save_invoice_settings(d["vat_mac_dinh"], d["nguong_giam_pct"]),
            self.ctrl.invoice_settings()).exec_()

    def labor_cost(self):
        row = self.panels["margins"][1].table.selected()
        form = FormDialog(self, f"Chi phí công thực tế · Hóa đơn #{row['ma_hoa_don']}", [
            ("chi_phi_cong", "Chi phí công thực tế (đ)", "money", True),
            ("ghi_chu_chi_phi_cong", "Căn cứ chi phí công", "memo", True)],
            lambda d: self.ctrl.record_labor_cost(row["ma_hoa_don"], d["chi_phi_cong"], d["ghi_chu_chi_phi_cong"]), row)
        if form.exec_() == QDialog.Accepted:
            self.refresh()

    def labor_settings(self):
        values = self.ctrl.invoice_settings()
        form = FormDialog(self, "Đơn giá giờ thợ dùng để tính chi phí công", [
            ("don_gia_gio_tho", "Đơn giá giờ thợ (đ/giờ)", "money", True)],
            lambda d: self.ctrl.save_labor_rate(d["don_gia_gio_tho"]), values)
        if form.exec_() == QDialog.Accepted:
            self.refresh()

    def export_data(self):
        active = self.tabs.currentWidget()
        if isinstance(active, QTabWidget):
            active = active.currentWidget()
        for key, (title, panel) in self.panels.items():
            if panel is active:
                rows = panel.table.visible_rows()
                scope = f"Kỳ chọn {period_label(self.loaded)}"
                if key in ("low", "overdue", "debts", "workshop"):
                    scope += f" · Số liệu hiện tại lúc {display(self.loaded_at)}"
                if key == "workshop":
                    scope += f" · {self.workshop_filter.currentText()}"
                if panel.search.text().strip():
                    scope += f" · Lọc {panel.column.currentText()} · {panel.search.text()}"
                empty = panel.empty_label.text().removeprefix("○  ")
                return title, scope, panel.columns, rows, panel.money_keys, panel.total_line(rows), empty
        rows = [{"scope": scope, "title": title, "value": self.cards[key].value.text(), "note": self.cards[key].detail.text()}
                for scope, specs in (("Trong kỳ", PERIOD_METRICS), ("Hiện tại", CURRENT_METRICS))
                for key, title, _ in specs]
        return "Tổng quan Garage", f"Kỳ {period_label(self.loaded)} · Tải lúc {display(self.loaded_at)}", [
            ("scope", "Phạm vi"), ("title", "Chỉ số"), ("value", "Giá trị"), ("note", "Chi tiết")], rows, set(), "", ""

    def export(self, format):
        self.ctrl.check(V.CHU_GARAGE)
        if self.loaded != self.selected_period() or not self.data:
            return
        title, scope, columns, rows, money_keys, footer, empty = self.export_data()
        scope += f" · Xuất tab đang xem · Người xuất {self.ctrl.phien.ho_ten} · Xuất lúc {display(self.ctrl.repair_clock())}"
        document = lambda: document_for(title, scope, columns, rows, money_keys, footer, empty)
        if format == "print":
            preview_report(self, title, document())
            return
        label = "Excel (*.xlsx)" if format == "xlsx" else "PDF (*.pdf)"
        filename = f"garage-bao-cao-{self.loaded[1]:%Y%m%d}.{format}"
        name, _ = QFileDialog.getSaveFileName(self, "Lưu báo cáo", filename, label)
        if not name:
            return
        path = Path(name)
        if path.suffix.lower() != "." + format:
            path = path.with_name(path.name + "." + format)
        if format == "xlsx":
            export_xlsx(path, title, scope, columns, rows, money_keys, footer)
        else:
            export_pdf(path, title, document())
        QMessageBox.information(self, "Xuất báo cáo", f"Đã lưu {path.name}")
