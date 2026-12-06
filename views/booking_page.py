"""Trang quản lý lịch hẹn sửa chữa."""
from PyQt5.QtCore import QDate, QTime, Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QTimeEdit, QTextEdit,
    QVBoxLayout, QWidget)

from config import BOOKING_SLOT_CAPACITY
from errors import LoiNghiepVu
from models.danh_muc import STATUS_LABELS
from models.trang_thai import TrangThaiLichHen as LH
from views.repair_pages import _ReceiveDialog
from views.widgets import CenteredDialog, DataTable, button, run


BOOKING_COLUMNS = [
    ("ma_lich_hen", "Mã hẹn"), ("ngay_hen", "Ngày"), ("gio_hen", "Giờ"),
    ("bien_so", "Biển số"), ("ten_khach", "Khách hàng"), ("so_dien_thoai", "Điện thoại"),
    ("noi_dung_yeu_cau", "Yêu cầu"), ("ten_ktv", "Kỹ thuật viên"), ("trang_thai", "Trạng thái"),
]


class BookingDialog(CenteredDialog):
    def __init__(self, parent, ctrl, booking=None):
        super().__init__(parent)
        self.ctrl = ctrl
        self.booking = booking
        self.setWindowTitle("Cập nhật lịch hẹn" if booking else "Đặt lịch sửa chữa mới")
        self.setMinimumWidth(590)
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.vehicle = QComboBox()
        self.vehicle.setEditable(True)
        self.vehicle.setInsertPolicy(QComboBox.NoInsert)
        self.vehicle.addItem("Nhập biển số xe mới hoặc chọn xe đã có", None)
        self.vehicles = ctrl.options("xe")
        for row in self.vehicles:
            self.vehicle.addItem(row["label"], row["id"])
        self.vehicle.currentIndexChanged.connect(self._vehicle_changed)
        form.addRow("Biển số", self.vehicle)

        self.customer_name = QLineEdit()
        self.phone = QLineEdit()
        self.phone.setPlaceholderText("09xxxxxxxx")
        form.addRow("Tên khách *", self.customer_name)
        form.addRow("Số điện thoại *", self.phone)

        self.appointment_date = QDateEdit(QDate.currentDate())
        self.appointment_date.setCalendarPopup(True)
        self.appointment_date.setDisplayFormat("dd/MM/yyyy")
        self.appointment_date.setMinimumDate(QDate.currentDate())
        self.appointment_time = QTimeEdit(QTime.currentTime().addSecs(3600))
        self.appointment_time.setDisplayFormat("HH:mm")
        self.appointment_time.setTime(QTime(self.appointment_time.time().hour(),
                                            30 if self.appointment_time.time().minute() >= 30 else 0))
        slot = QHBoxLayout()
        slot.addWidget(self.appointment_date)
        slot.addWidget(self.appointment_time)
        form.addRow("Thời gian hẹn *", slot)

        self.technician = QComboBox()
        self.technician.addItem("Chưa phân công", None)
        for row in ctrl.options("ktv"):
            self.technician.addItem(row["label"], row["id"])
        form.addRow("Kỹ thuật viên", self.technician)

        self.status = QComboBox()
        for state in (LH.CHO_XAC_NHAN, LH.DA_XAC_NHAN):
            self.status.addItem(STATUS_LABELS[state.value], state.value)
        form.addRow("Trạng thái", self.status)

        self.request = QTextEdit()
        self.request.setAcceptRichText(False)
        self.request.setMaximumHeight(120)
        self.request.setPlaceholderText("Mô tả yêu cầu kiểm tra hoặc sửa chữa")
        form.addRow("Nội dung yêu cầu *", self.request)
        layout.addLayout(form)

        self.error = QLabel()
        self.error.setStyleSheet("color: #b42318;")
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Lưu lịch hẹn")
        buttons.button(QDialogButtonBox.Save).setProperty("primary", True)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        if booking:
            index = self.vehicle.findData(booking.get("bien_so"))
            if index >= 0:
                self.vehicle.setCurrentIndex(index)
            else:
                self.vehicle.setEditText(booking.get("bien_so") or "")
            self.customer_name.setText(booking["ten_khach"])
            self.phone.setText(booking["so_dien_thoai"])
            self.appointment_date.setDate(QDate(booking["ngay_hen"].year, booking["ngay_hen"].month,
                                                booking["ngay_hen"].day))
            self.appointment_time.setTime(QTime(booking["gio_hen"].hour, booking["gio_hen"].minute))
            self.technician.setCurrentIndex(max(0, self.technician.findData(booking.get("ma_ktv_phu_trach"))))
            self.status.setCurrentIndex(max(0, self.status.findData(booking["trang_thai"])))
            self.request.setPlainText(booking["noi_dung_yeu_cau"])

    def _vehicle_changed(self, index):
        if index <= 0:
            return
        row = self.vehicles[index - 1]
        self.customer_name.setText(row.get("ho_ten") or "")
        self.phone.setText(row.get("so_dien_thoai") or "")

    def save(self):
        try:
            selected_index = self.vehicle.currentIndex()
            vehicle = self.vehicles[selected_index - 1] if selected_index > 0 else None
            plate = self.vehicle.currentData() or self.vehicle.currentText().strip()
            args = (
                plate, vehicle.get("ma_kh") if vehicle else None, self.customer_name.text(), self.phone.text(),
                self.appointment_date.date().toPyDate(), self.appointment_time.time().toPyTime(),
                self.request.toPlainText(), self.technician.currentData(), self.status.currentData(),
            )
            if self.booking:
                self.ctrl.cap_nhat_lich_hen(self.booking["ma_lich_hen"], *args)
            else:
                self.ctrl.tao_lich_hen(*args)
            self.accept()
        except Exception as exc:
            self.error.setText(str(exc))


class BookingPage(QWidget):
    def __init__(self, ctrl, open_detail=None):
        super().__init__()
        self.ctrl = ctrl
        self.open_detail = open_detail
        layout = QVBoxLayout(self)
        filters = QHBoxLayout()
        filters.addWidget(QLabel("Ngày hẹn"))
        self.day = QDateEdit(QDate.currentDate())
        self.day.setCalendarPopup(True)
        self.day.setDisplayFormat("dd/MM/yyyy")
        self.day.dateChanged.connect(lambda _: run(self, self.refresh))
        filters.addWidget(self.day)
        filters.addWidget(QLabel("Trạng thái"))
        self.status = QComboBox()
        self.status.addItem("Tất cả", None)
        for state in LH:
            self.status.addItem(STATUS_LABELS[state.value], state.value)
        self.status.currentIndexChanged.connect(lambda _: run(self, self.refresh))
        filters.addWidget(self.status)
        filters.addStretch()
        button("Đặt lịch mới", self.create_booking, filters, True)
        button("Sửa", self.edit_booking, filters)
        button("Xác nhận", self.confirm_booking, filters)
        button("Hủy lịch", self.cancel_booking, filters)
        button("Tiếp nhận xe", self.receive_vehicle, filters)
        button("Tải lại", self.refresh, filters)
        layout.addLayout(filters)

        self.table = DataTable(BOOKING_COLUMNS, stretch_col=6)
        self.table.doubleClicked.connect(lambda _: run(self, self.edit_booking))
        layout.addWidget(self.table, 1)
        self.note = QLabel()
        self.note.setProperty("muted", True)
        layout.addWidget(self.note)

    def refresh(self):
        rows = self.ctrl.lay_danh_sach_lich_hen(self.day.date().toPyDate(), self.status.currentData())
        self.table.fill(rows)
        colors = {
            LH.CHO_XAC_NHAN.value: QColor("#fff7d6"),
            LH.DA_XAC_NHAN.value: QColor("#dff4ff"),
            LH.DA_TIEP_NHAN.value: QColor("#dcfce7"),
            LH.DA_HUY.value: QColor("#f1f5f9"),
        }
        for row_index, row in enumerate(rows):
            color = colors[row["trang_thai"]]
            for column in range(self.table.columnCount()):
                item = self.table.item(row_index, column)
                if item:
                    item.setBackground(color)
        self.note.setText(f"{len(rows)} lịch hẹn trong ngày đã chọn · Tối đa {BOOKING_SLOT_CAPACITY} xe trong cùng khung giờ.")

    def create_booking(self):
        if BookingDialog(self, self.ctrl).exec_() == QDialog.Accepted:
            self.refresh()

    def edit_booking(self):
        booking = self.table.selected()
        if booking["trang_thai"] in (LH.DA_TIEP_NHAN.value, LH.DA_HUY.value):
            raise LoiNghiepVu("Lịch hẹn đã kết thúc và không thể chỉnh sửa.")
        if BookingDialog(self, self.ctrl, booking).exec_() == QDialog.Accepted:
            self.refresh()

    def confirm_booking(self):
        booking = self.table.selected()
        if booking["trang_thai"] != LH.CHO_XAC_NHAN.value:
            raise LoiNghiepVu("Chỉ xác nhận lịch đang chờ xác nhận.")
        self.ctrl.cap_nhat_lich_hen(
            booking["ma_lich_hen"], booking.get("bien_so"), booking.get("ma_khach_hang"),
            booking["ten_khach"], booking["so_dien_thoai"], booking["ngay_hen"], booking["gio_hen"],
            booking["noi_dung_yeu_cau"], booking.get("ma_ktv_phu_trach"), LH.DA_XAC_NHAN.value)
        self.refresh()

    def cancel_booking(self):
        booking = self.table.selected()
        if QMessageBox.question(self, "Hủy lịch hẹn", "Xác nhận hủy lịch hẹn đã chọn?",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.ctrl.huy_lich_hen(booking["ma_lich_hen"])
            self.refresh()

    def receive_vehicle(self):
        booking = self.table.selected()
        if booking["trang_thai"] != LH.DA_XAC_NHAN.value:
            raise LoiNghiepVu("Lịch hẹn cần được xác nhận trước khi tiếp nhận xe.")
        if not booking.get("xe_da_dang_ky"):
            raise LoiNghiepVu("Hãy đăng ký khách hàng và xe trong mục Khách hàng & xe trước khi tiếp nhận.")
        dialog = _ReceiveDialog(self, self.ctrl, booking=booking)
        if dialog.exec_() == QDialog.Accepted and dialog.result_order_id:
            self.refresh()
            if self.open_detail:
                self.open_detail(dialog.result_order_id)