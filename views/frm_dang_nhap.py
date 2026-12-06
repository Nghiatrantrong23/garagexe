from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import (
    QFormLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from controllers.ctrl_xac_thuc import CtrlXacThuc
from errors import LoiNghiepVu
from models.phien_dang_nhap import PhienDangNhap


class FrmDangNhap(QWidget):
    """Boundary của UC01. Phát tín hiệu khi đăng nhập thành công."""

    dang_nhap_thanh_cong = pyqtSignal(PhienDangNhap)

    def __init__(self, ctrl: CtrlXacThuc | None = None):
        super().__init__()
        self._ctrl = ctrl or CtrlXacThuc()
        self.setWindowTitle("Đăng nhập - Quản lý Garage")
        self.setFixedSize(440, 390)

        self.txt_ten_dn = QLineEdit()
        self.txt_mat_khau = QLineEdit()
        self.txt_mat_khau.setEchoMode(QLineEdit.Password)
        self.btn_dang_nhap = QPushButton("Đăng nhập")
        self.btn_dang_nhap.setProperty("primary", True)
        self.btn_dang_nhap.setDefault(True)

        form = QFormLayout()
        form.addRow("Tên đăng nhập:", self.txt_ten_dn)
        form.addRow("Mật khẩu:", self.txt_mat_khau)
        bo_cuc = QVBoxLayout(self)
        bo_cuc.setContentsMargins(36, 28, 36, 28)
        brand = QLabel("GARAGE XE")
        brand.setObjectName("pageTitle")
        bo_cuc.addWidget(brand)
        intro = QLabel("Đăng nhập để quản lý hoạt động garage")
        intro.setProperty("muted", True)
        bo_cuc.addWidget(intro)
        bo_cuc.addSpacing(18)
        bo_cuc.addLayout(form)
        bo_cuc.addSpacing(12)
        bo_cuc.addWidget(self.btn_dang_nhap)
        self.txt_ten_dn.setFocus()

        self.btn_dang_nhap.clicked.connect(self.xu_ly_nut_dang_nhap)
        self.txt_mat_khau.returnPressed.connect(self.xu_ly_nut_dang_nhap)

    def xu_ly_nut_dang_nhap(self):
        ten_dn = self.txt_ten_dn.text().strip()
        mat_khau = self.txt_mat_khau.text()

        # SD01 bước 2: kiểm tra dữ liệu nhập khác rỗng
        if not ten_dn or not mat_khau:
            QMessageBox.warning(self, "Thiếu thông tin", "Vui lòng nhập đủ thông tin")
            return

        self.btn_dang_nhap.setEnabled(False)
        try:
            phien = self._ctrl.dang_nhap(ten_dn, mat_khau)
        except LoiNghiepVu as loi:
            QMessageBox.warning(self, "Đăng nhập thất bại", str(loi))
            self.txt_mat_khau.clear()
            return
        except Exception as loi:  # lỗi hệ thống (mất kết nối DB...)
            from views.widgets import show_error
            show_error(self, loi)
            return
        finally:
            self.btn_dang_nhap.setEnabled(True)

        self.dang_nhap_thanh_cong.emit(phien)
