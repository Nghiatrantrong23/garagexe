from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QHeaderView, QSizePolicy

from models.trang_thai import TrangThaiCongViec as CV
from views.widgets import DataTable


class RepairTable(DataTable):
    def __init__(self, columns):
        super().__init__(columns, stretch_col=-1)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.horizontalHeader().setMinimumSectionSize(36)
        self.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.setMinimumHeight(120)

    def fill(self, rows):
        super().fill(rows)
        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        for i, (key, _) in enumerate(self.columns):
            if key in ("so_luong", "so_luong_xuat", "so_luong_da_tra", "so_luong_thuc_dung"):
                header.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        progress = next((i for i,(key,_) in enumerate(self.columns) if key == "trang_thai_cong_viec"), None)
        if progress is None:
            return
        tones = {CV.CHO_THUC_HIEN: ("#435561", "#e6edf0"),
                 CV.DANG_THUC_HIEN: ("#16478b", "#e0edff"),
                 CV.HOAN_THANH: ("#106744", "#d5f5df")}
        for i in range(self.rowCount()):
            row = self.item(i, 0).data(Qt.UserRole)
            state = row["trang_thai_cong_viec"]
            if state == CV.HOAN_THANH:
                for j in range(self.columnCount()):
                    self.item(i, j).setBackground(QColor("#F0FDF4"))
            foreground, background = tones[state]
            item = self.item(i, progress)
            item.setForeground(QColor(foreground))
            item.setBackground(QColor(background))
            item.setTextAlignment(Qt.AlignCenter)
