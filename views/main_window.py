from PyQt5.QtCore import QSignalBlocker, Qt, pyqtSignal
from PyQt5.QtWidgets import (QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QListWidget,
    QMainWindow, QMessageBox, QPushButton, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from controllers.ctrl_garage import CtrlGarage
from controllers.ctrl_xac_thuc import CtrlXacThuc
from models.danh_muc import STATUS_LABELS
from models.trang_thai import VaiTro as V
from views.booking_page import BookingPage
from views.catalog_pages import CatalogTabs, InventoryPage, UsersPage
from views.finance_pages import InvoicesPage
from views.repair_pages import OrdersPage, RepairPage
from views.report_page import ReportPage
from views.widgets import FormDialog, run


class MainWindow(QMainWindow):
    dang_xuat = pyqtSignal()

    def __init__(self, phien):
        super().__init__()
        self.phien = phien
        self.ctrl = CtrlGarage(phien)
        self.setWindowTitle("Garage Xe · Quản lý vận hành")
        screen = QApplication.primaryScreen().availableGeometry()
        self.setMinimumSize(min(960, screen.width()-24), min(620, screen.height()-52))
        self.resize(min(1280, screen.width()-24), min(820, screen.height()-52))
        self.move(screen.center() - self.rect().center())
        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        sidebar = QFrame()
        self.sidebar = sidebar
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(278)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(20, 26, 20, 22)
        brand = QLabel("GARAGE XE")
        brand.setObjectName("brand")
        side.addWidget(brand)
        subtitle = QLabel("QUẢN LÝ VẬN HÀNH")
        subtitle.setObjectName("sideSubtitle")
        side.addWidget(subtitle)
        side.addSpacing(28)
        self.nav = QListWidget()
        self.nav.setObjectName("navigation")
        self.nav.setWordWrap(True)
        self.nav.setTextElideMode(Qt.ElideNone)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.entries = []
        if self.ctrl.allowed(V.CHU_GARAGE):
            self.entries.append(("Tổng quan & báo cáo", lambda: ReportPage(self.ctrl, self.open_report_detail)))
        if self.ctrl.allowed(V.TIEP_NHAN):
            self.entries.append(("Khách hàng & xe", lambda: CatalogTabs(self.ctrl, ["khach_hang", "xe", "hang_xe"], self.open_repair)))
            self.entries.append(("Lịch hẹn sửa chữa", lambda: BookingPage(self.ctrl, self.open_repair)))
        self.entries.append(("Sửa chữa & xuất kho" if self.ctrl.allowed(V.NHAN_VIEN_KHO) else "Tiếp nhận & sửa chữa",
            lambda: OrdersPage(self.ctrl, open_detail=self.open_repair)))
        self.entries.append(("Lịch sử sửa chữa", lambda: OrdersPage(self.ctrl, history=True, open_detail=self.open_repair)))
        if self.ctrl.allowed(V.NHAN_VIEN_KHO):
            self.entries.append(("Kho & nhà cung cấp", lambda: InventoryPage(self.ctrl)))
        if self.ctrl.allowed(V.TIEP_NHAN, V.KY_THUAT_VIEN):
            self.entries.append(("Danh mục dịch vụ", lambda: CatalogTabs(self.ctrl, ["dich_vu"])))
        if self.ctrl.allowed(V.TIEP_NHAN):
            self.entries.append(("Hóa đơn & công nợ", lambda: InvoicesPage(self.ctrl)))
        if self.ctrl.allowed(V.CHU_GARAGE):
            self.entries.append(("Nhân viên & phân quyền", lambda: UsersPage(self.ctrl)))
        self.nav.addItems([label for label, _ in self.entries])
        side.addWidget(self.nav, 1)
        person = QLabel(phien.ho_ten + "\n" + STATUS_LABELS.get(phien.ten_vai_tro, phien.ten_vai_tro))
        person.setTextFormat(0)
        person.setWordWrap(True)
        person.setObjectName("sideUser")
        side.addWidget(person)
        password = QPushButton("Đổi mật khẩu")
        password.clicked.connect(lambda: run(self, self.change_password))
        side.addWidget(password)
        logout = QPushButton("Đăng xuất")
        logout.clicked.connect(self.dang_xuat.emit)
        side.addWidget(logout)
        layout.addWidget(sidebar)
        content = QWidget()
        box = QVBoxLayout(content)
        box.setContentsMargins(26, 24, 26, 20)
        self.heading = QLabel()
        self.heading.setObjectName("pageTitle")
        top = QHBoxLayout()
        self.nav_toggle = QPushButton("Ẩn menu")
        self.nav_toggle.clicked.connect(self.toggle_sidebar)
        top.addWidget(self.nav_toggle)
        top.addWidget(self.heading, 1)
        box.addLayout(top)
        self.stack = QStackedWidget()
        self.stack.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        box.addWidget(self.stack, 1)
        layout.addWidget(content, 1)
        self.setCentralWidget(root)
        self.pages = {}
        self.repair_page = None
        self.nav.currentRowChanged.connect(lambda index: run(self, lambda: self.open_page(index)))
        self.nav.setCurrentRow(0)
        self.statusBar().showMessage(f"{phien.ho_ten} · {STATUS_LABELS.get(phien.ten_vai_tro, phien.ten_vai_tro)} · Đã kết nối PostgreSQL")
        if self.width() < 1120:
            self.toggle_sidebar()

    def toggle_sidebar(self):
        show = self.sidebar.isHidden()
        self.sidebar.setVisible(show)
        self.nav_toggle.setText("Ẩn menu" if show else "Mở menu")

    def open_page(self, index, detail=None):
        if index < 0:
            return
        self.ctrl.check()
        label, factory = self.entries[index]
        self.heading.setText(label)
        if index not in self.pages:
            self.pages[index] = factory()
            self.stack.addWidget(self.pages[index])
        page = self.pages[index]
        self.stack.setCurrentWidget(page)
        if self.repair_page:
            self.repair_page.close_invoice_page()
            self.stack.removeWidget(self.repair_page)
            self.repair_page.deleteLater()
            self.repair_page = None
        self.heading.show()
        if detail == "debt":
            page.open_debts()
        elif detail:
            page.open_queue(detail)
        else:
            page.refresh()

    def open_repair(self, order_id):
        origin = self.nav.currentRow()
        page = RepairPage(self.stack, self.ctrl, order_id, lambda: self.open_page(origin))
        previous = self.repair_page
        self.repair_page = page
        self.stack.addWidget(page)
        self.stack.setCurrentWidget(page)
        self.heading.hide()
        if previous:
            previous.close_invoice_page()
            self.stack.removeWidget(previous)
            previous.deleteLater()

    def open_report_detail(self, destination):
        label = "Hóa đơn & công nợ" if destination == "debt" else "Sửa chữa & xuất kho"
        index = next(i for i, (name, _) in enumerate(self.entries) if name == label)
        with QSignalBlocker(self.nav):
            self.nav.setCurrentRow(index)
        self.open_page(index, destination)

    def change_password(self):
        form = FormDialog(self, "Đổi mật khẩu cá nhân", [
            ("old", "Mật khẩu hiện tại", "password", True),
            ("new", "Mật khẩu mới", "password", True),
            ("repeat", "Nhập lại mật khẩu mới", "password", True)],
            lambda d: CtrlXacThuc().doi_mat_khau(self.phien, d["old"], d["new"], d["repeat"]))
        if form.exec_() == QDialog.Accepted:
            QMessageBox.information(self, "Đổi mật khẩu", "Đã lưu mật khẩu mới. Hãy đăng nhập lại.")
            self.dang_xuat.emit()
