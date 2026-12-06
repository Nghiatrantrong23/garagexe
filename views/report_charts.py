"""Biểu đồ Qt cho màn tổng quan, dùng cùng dữ liệu với các bảng báo cáo."""
from datetime import timedelta
from decimal import Decimal
from math import ceil, floor, log10

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFontMetrics, QPainter, QPen
from PyQt5.QtWidgets import QToolTip, QWidget

from formatting import format_number
from views.widgets import display


INVOICED_COLOR = "#117b89"
RECEIVED_COLOR = "#b65e22"


def money(value):
    return "—" if value is None else f"{display(Decimal(value))} đ"


def compact_amount(value):
    for base, unit in ((1000000000, " tỷ"), (1000000, " tr"), (1000, " nghìn")):
        if abs(value) >= base:
            return format_number(value / base, 1) + unit
    return format_number(round(value))


def date_buckets(rows, start, end):
    days = (end - start).days + 1
    stride = max(1, ceil(days / 24))
    bins = [{"from": start + timedelta(days=i),
             "to": start + timedelta(days=min(i + stride, days) - 1),
             "billed": Decimal(0), "received": Decimal(0)}
            for i in range(0, days, stride)]
    for row in rows:
        index = (row["ngay"] - start).days
        if 0 <= index < days:
            bins[index // stride]["billed"] += row["tien_hoa_don"]
            bins[index // stride]["received"] += row["da_thu"]
    return bins, stride


class ReportChart(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(172)
        self.setMouseTracking(True)
        self.hit_regions = []

    def mouseMoveEvent(self, event):
        for rect, message in self.hit_regions:
            if rect.contains(QPointF(event.pos())):
                QToolTip.showText(event.globalPos(), message, self)
                return
        QToolTip.hideText()

    def empty(self, painter, label):
        painter.setPen(QColor("#435e6d"))
        painter.drawText(self.rect(), Qt.AlignCenter | Qt.TextWordWrap, label)


class DailyChart(ReportChart):
    def __init__(self):
        super().__init__()
        self.points = []
        self.step = 1
        self.setAccessibleName("Biểu đồ tổng hóa đơn và thực thu theo thời gian")

    def set_series(self, rows, start, end):
        self.points, self.step = date_buckets(rows, start, end) if rows else ([], 1)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        self.hit_regions = []
        if not self.points:
            self.empty(painter, "Chưa có hóa đơn hoặc khoản thu trong kỳ này.")
            return
        width = self.width()
        plot = QRectF(85, 31, max(width - 98, 20), self.height() - 64)
        peak = max(float(max(p["billed"], p["received"])) for p in self.points)
        target = max(peak / 4, 1)
        base = 10 ** floor(log10(target))
        scale = 4 * base * next(step for step in (1, 2, 2.5, 5, 10) if step * base >= target)
        for part in range(5):
            y = plot.bottom() - plot.height() * part / 4
            painter.setPen(QPen(QColor("#dce6ea"), 1))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(QColor("#435e6d"))
            painter.drawText(QRectF(2, y - 9, 77, 18), Qt.AlignRight | Qt.AlignVCenter,
                             compact_amount(scale * part / 4))
        step_width = plot.width() / len(self.points)
        bar_width = min(step_width * 0.3, 28)
        tick_step = max(1, ceil(len(self.points) / max(2, int(plot.width() / 60))))
        for i, point in enumerate(self.points):
            center = plot.left() + (i + 0.5) * step_width
            for index, (key, color) in enumerate((("billed", INVOICED_COLOR), ("received", RECEIVED_COLOR))):
                height = float(point[key]) / scale * plot.height()
                x = center + (index - 1) * (bar_width + 2) + 1
                painter.fillRect(QRectF(x, plot.bottom() - height, bar_width, height), QColor(color))
            if i % tick_step == 0:
                painter.setPen(QColor("#435e6d"))
                painter.drawText(QRectF(center - 29, plot.bottom() + 4, 58, 19), Qt.AlignCenter,
                                 point["from"].strftime("%d/%m"))
            dates = display(point["from"])
            if point["to"] != point["from"]:
                dates += " – " + display(point["to"])
            self.hit_regions.append((QRectF(center - step_width / 2, plot.top(), step_width, plot.height()),
                f"{dates}\nTổng hóa đơn {money(point['billed'])}\nThực thu {money(point['received'])}"))
        legend_x = 9
        fm = QFontMetrics(painter.font())
        for label, color in (("Tổng hóa đơn", INVOICED_COLOR), ("Thực thu", RECEIVED_COLOR)):
            painter.fillRect(QRectF(legend_x, 9, 9, 9), QColor(color))
            painter.setPen(QColor("#223e4c"))
            painter.drawText(QPointF(legend_x + 14, 17), label)
            legend_x += fm.horizontalAdvance(label) + 26
        if self.step > 1:
            painter.setPen(QColor("#435e6d"))
            painter.drawText(QRectF(4, self.height() - 17, width - 8, 17), Qt.AlignRight,
                             f"Gộp theo nhóm {self.step} ngày")


class ServiceChart(ReportChart):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.setAccessibleName("Năm dịch vụ có tiền công cao nhất trong kỳ")

    def set_rows(self, rows):
        self.rows = sorted(rows, key=lambda row: row["tien_cong"], reverse=True)[:5]
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        self.hit_regions = []
        if not self.rows:
            self.empty(painter, "Chưa có tiền công dịch vụ trong kỳ này.")
            return
        largest = max(row["tien_cong"] for row in self.rows)
        fm = QFontMetrics(painter.font())
        full_width = self.width() - 16
        row_height = min(36, (self.height() - 10) / len(self.rows))
        for i, row in enumerate(self.rows):
            top = i * row_height + 5
            value = money(row["tien_cong"])
            money_width = fm.horizontalAdvance(value) + 8
            name = fm.elidedText(row["ten_dich_vu"], Qt.ElideRight, max(36, full_width - money_width))
            painter.setPen(QColor("#223e4c"))
            painter.drawText(QRectF(8, top, full_width - money_width, 19), Qt.AlignLeft | Qt.AlignVCenter, name)
            painter.drawText(QRectF(8, top, full_width, 19), Qt.AlignRight | Qt.AlignVCenter, value)
            painter.fillRect(QRectF(8, top + 22, full_width, 7), QColor("#e7f0f1"))
            painter.fillRect(QRectF(8, top + 22, full_width * float(row["tien_cong"] / largest), 7), QColor(INVOICED_COLOR))
            self.hit_regions.append((QRectF(8, top, full_width, row_height),
                f"{row['ten_dich_vu']}\nTiền công {value}"))
