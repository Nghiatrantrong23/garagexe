from datetime import date
from decimal import Decimal

from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QTableWidgetItem, QVBoxLayout, QWidget)

from views.report_charts import money
from views.widgets import DataTable, display, normalized, run
from models.trang_thai import TrangThaiPhieu as P


class MetricCard(QFrame):
    def __init__(self, title, parent, action):
        super().__init__(parent)
        self.setObjectName("metricCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(100)
        self.setFocusPolicy(Qt.StrongFocus)
        self.action = action
        self.title = title
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(3)
        self.name = QLabel(title + " ↗")
        self.name.setObjectName("metricName")
        self.value = QLabel("—")
        self.value.setObjectName("metricValue")
        self.detail = QLabel()
        self.detail.setObjectName("metricDetail")
        for label in (self.name, self.value, self.detail):
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
            label.setWordWrap(True)
            layout.addWidget(label)
        layout.addStretch()

    def click(self):
        run(self, self.action)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.click()
        else:
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.click()
        else:
            super().keyPressEvent(event)

    def update_value(self, value, detail, tone="normal"):
        self.value.setText(value)
        self.detail.setText(detail)
        self.setAccessibleName(f"{self.title}. {value}. {detail}. Xem chi tiết")
        if self.property("tone") != tone:
            self.setProperty("tone", tone)
            for widget in (self, self.value):
                widget.style().unpolish(widget)
                widget.style().polish(widget)


class ReportItem(QTableWidgetItem):
    def __init__(self, value, label):
        super().__init__(label)
        if isinstance(value, (int, float, Decimal, date)) and not isinstance(value, bool):
            self.sort_key = (0, value)
        else:
            self.sort_key = (int(value is None), normalized(label))

    def __lt__(self, other):
        if isinstance(other, ReportItem):
            if self.sort_key[0] != other.sort_key[0]:
                return self.sort_key[0] < other.sort_key[0]
            try:
                return self.sort_key[1] < other.sort_key[1]
            except TypeError:
                pass
        return super().__lt__(other)


class ReportTable(DataTable):
    def __init__(self, columns, money_keys):
        super().__init__(columns)
        self.money_keys = set(money_keys)
        self.filter_column = -1
        self.horizontalHeader().setStretchLastSection(self.columnCount() <= 7)
        self.horizontalHeader().setToolTip("Bấm tiêu đề cột để đổi thứ tự sắp xếp.")
        self.horizontalHeader().setSortIndicatorShown(True)
        for index in range(self.columnCount()):
            self.horizontalHeaderItem(index).setToolTip("Bấm để sắp xếp theo cột này")

    def make_item(self, value, column):
        key = self.columns[column][0]
        currency = key in self.money_keys
        item = ReportItem(value, money(value) if currency else display(value, key))
        if value is not None and key in {"gio_thuc_te", "gio_so_sanh", "gio_dinh_muc"}:
            item.setText(f"{value:.2f}".replace(".", ","))
        if currency or isinstance(value, (int, float, Decimal)) and not isinstance(value, bool) and not key.startswith("ma_"):
            item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        if key == "trang_thai_sua_chua":
            background, foreground = {P.DA_DONG: ("#e5f6eb", "#12623b"), P.DA_HUY: ("#fce9e9", "#991b1b"),
                                      P.KHACH_TU_CHOI: ("#fce9e9", "#991b1b"), P.CHO_PHU_TUNG: ("#fff2e2", "#8c4a13")}.get(value, ("#e8f1ff", "#1d4e89"))
            item.setBackground(QColor(background))
            item.setForeground(QColor(foreground))
        return item

    def fill(self, rows):
        super().fill(rows)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.resizeColumnsToContents()
        for index, (key, _) in enumerate(self.columns):
            if key in {"gio_thuc_te", "gio_so_sanh"}:
                for row in range(self.rowCount()):
                    value = self.item(row, 0).data(Qt.UserRole).get(key)
                    if value is not None:
                        self.item(row,index).setToolTip(f"{value*3600:.2f}".replace(".", ",") + " giây")
            if key in self.money_keys:
                self.setColumnWidth(index, min(165, max(116, self.columnWidth(index))))
            else:
                self.setColumnWidth(index, min(260, max(90, self.columnWidth(index) + 12)))

    def filter(self, query):
        self.query = query
        words = normalized(query).split()
        columns = range(self.columnCount()) if self.filter_column < 0 else (self.filter_column,)
        for row in range(self.rowCount()):
            value = normalized(" ".join(self.item(row, c).text() for c in columns))
            self.setRowHidden(row, not all(word in value for word in words))

    def visible_rows(self):
        return [self.item(i, 0).data(Qt.UserRole)
                for i in range(self.rowCount()) if not self.isRowHidden(i)]


class ReportPanel(QWidget):
    def __init__(self, columns, empty, money_keys=(), totals=()):
        super().__init__()
        self.columns = columns
        self.empty_text = empty
        self.money_keys = set(money_keys)
        self.totals = totals
        layout = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        self.column = QComboBox()
        self.column.addItem("Tất cả các cột", -1)
        for i, (_, label) in enumerate(columns):
            self.column.addItem(label, i)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Nhập nội dung để lọc")
        self.search.setClearButtonEnabled(True)
        toolbar.addWidget(QLabel("Lọc theo cột"))
        toolbar.addWidget(self.column)
        toolbar.addWidget(self.search, 1)
        self.toolbar = toolbar
        layout.addLayout(toolbar)
        self.table = ReportTable(columns, money_keys)
        layout.addWidget(self.table, 1)
        self.empty_label = QLabel()
        self.empty_label.setObjectName("reportEmpty")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.empty_label, 1)
        self.footer = QLabel()
        self.footer.setObjectName("reportTotals")
        self.footer.setWordWrap(True)
        layout.addWidget(self.footer)
        hint = QLabel("Bấm tiêu đề cột để sắp xếp. Báo cáo xuất theo các dòng đang hiển thị.")
        hint.setProperty("muted", True)
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.column.currentIndexChanged.connect(self.apply_filter)
        self.search.textChanged.connect(self.apply_filter)
        self.table.horizontalHeader().sortIndicatorChanged.connect(lambda *_: QTimer.singleShot(0, self.apply_filter))

    def fill(self, rows):
        self.table.fill(rows)
        self.apply_filter()

    def apply_filter(self, *_):
        self.table.filter_column = self.column.currentData()
        self.table.filter(self.search.text())
        rows = self.table.visible_rows()
        self.table.setVisible(bool(rows))
        self.empty_label.setVisible(not rows)
        self.empty_label.setText("○  " + ("Không có dòng phù hợp với bộ lọc." if self.table.rowCount() else self.empty_text))
        text = self.total_line(rows)
        self.footer.setVisible(bool(text))
        self.footer.setText(text)

    def total_line(self, rows):
        if not rows or not self.totals:
            return ""
        totals = []
        for key, label in self.totals:
            values = [row.get(key) for row in rows]
            if any(value is None for value in values):
                value = "Chưa đủ dữ liệu"
            else:
                total = sum(values)
                value = money(total) if key in self.money_keys else display(Decimal(total))
            totals.append(f"{label} {value}")
        return "Tổng cộng  ·  " + "  ·  ".join(totals)
