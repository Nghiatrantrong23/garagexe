"""
Màn hình chi tiết khách hàng toàn diện:
- Thông tin cá nhân/công ty, MST, Ghi chú, Zalo/Gọi nhanh
- Danh sách các xe của khách (có nút tiếp nhận xe nhanh)
- Lịch sử sửa chữa & bảo dưỡng
- Tổng quan tài chính & công nợ hiện tại
"""
from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QTabWidget,
    QWidget, QPushButton, QGridLayout, QGroupBox, QMessageBox
)
from views.widgets import CenteredDialog, DataTable, FormDialog, button, display


class CustomerDetailDialog(CenteredDialog):
    def __init__(self, parent, ctrl, customer_row, on_receive_car=None):
        super().__init__(parent)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.ctrl = ctrl
        self.customer = customer_row
        self.on_receive_car = on_receive_car
        self.ma_kh = customer_row.get("ma_kh")

        self.setWindowTitle(f"Hồ sơ khách hàng · {customer_row.get('ho_ten')} (KH{int(self.ma_kh):04d})")
        self.resize(960, 640)

        layout = QVBoxLayout(self)

        # Header thông tin tóm tắt
        header = QWidget()
        h_box = QHBoxLayout(header)
        h_box.setContentsMargins(0, 0, 0, 8)

        info_left = QVBoxLayout()
        loai_khach = customer_row.get("loai_khach") or "Cá nhân"
        name_lbl = QLabel(f"<b>{customer_row.get('ho_ten')}</b> · {loai_khach}")
        name_lbl.setStyleSheet("font-size: 14pt; color: #12394a;")
        info_left.addWidget(name_lbl)

        sub_info = f"SĐT: <b>{customer_row.get('so_dien_thoai', '—')}</b> | Địa chỉ: {customer_row.get('dia_chi') or '—'}"
        if customer_row.get("ma_so_thue"):
            sub_info += f" | MST: <b>{customer_row.get('ma_so_thue')}</b>"
        sub_lbl = QLabel(sub_info)
        sub_lbl.setProperty("muted", True)
        info_left.addWidget(sub_lbl)
        h_box.addLayout(info_left, 1)

        # Nút gọi / Zalo nhanh
        sdt = customer_row.get("so_dien_thoai", "")
        if sdt:
            zalo_btn = QPushButton("Nhắn Zalo")
            zalo_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(f"https://zalo.me/{sdt}")))
            h_box.addWidget(zalo_btn)

            call_btn = QPushButton("Gọi điện")
            call_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(f"tel:{sdt}")))
            h_box.addWidget(call_btn)

        layout.addWidget(header)

        # Các thẻ thống kê nhanh (KPI cards)
        cards = QGridLayout()
        self.kpi_cars = QLabel("0 xe")
        self.kpi_debt = QLabel("0 đ")
        self.kpi_total_spent = QLabel("0 đ")
        self.kpi_last_visit = QLabel("—")

        for lbl in (self.kpi_cars, self.kpi_debt, self.kpi_total_spent, self.kpi_last_visit):
            lbl.setObjectName("metric")
            lbl.setStyleSheet("font-size: 15pt; font-weight: bold; color: #087e8b;")

        for idx, (title, widget) in enumerate([
            ("Số xe đang quản lý", self.kpi_cars),
            ("Công nợ hiện tại", self.kpi_debt),
            ("Tổng giá trị hóa đơn", self.kpi_total_spent),
            ("Lần ghé gần nhất", self.kpi_last_visit),
        ]):
            gb = QGroupBox(title)
            v = QVBoxLayout(gb)
            v.addWidget(widget)
            cards.addWidget(gb, 0, idx)

        layout.addLayout(cards)

        # Tab chi tiết
        self.tabs = QTabWidget()
        self.tabs.tabBar().setElideMode(Qt.ElideNone)
        self.tabs.tabBar().setExpanding(False)

        # Tab 1: Danh sách xe của khách
        tab_cars = QWidget()
        cars_layout = QVBoxLayout(tab_cars)
        cars_btn_bar = QHBoxLayout()
        button("Tiếp nhận xe đã chọn", self._receive_selected_car, cars_btn_bar, primary=True)
        cars_btn_bar.addStretch()
        cars_layout.addLayout(cars_btn_bar)

        self.table_cars = DataTable([
            ("bien_so", "Biển số"),
            ("ten_hang_xe", "Hãng xe"),
            ("doi_xe", "Dòng xe"),
            ("mau_sac", "Màu sắc"),
            ("nam_san_xuat", "Năm SX"),
            ("so_odo", "Số KM gần nhất"),
            ("han_dang_kiem", "Hạn đăng kiểm"),
            ("han_bao_hiem", "Hạn bảo hiểm"),
        ])
        cars_layout.addWidget(self.table_cars)
        self.tabs.addTab(tab_cars, "Danh sách xe")

        # Tab 2: Lịch sử sửa chữa
        tab_orders = QWidget()
        orders_layout = QVBoxLayout(tab_orders)
        self.table_orders = DataTable([
            ("ma_psc", "Mã phiếu"),
            ("bien_so", "Biển số"),
            ("ngay_tiep_nhan", "Ngày tiếp nhận"),
            ("tinh_trang_ban_dau", "Tình trạng ban đầu"),
            ("trang_thai_sua_chua", "Trạng thái"),
        ])
        orders_layout.addWidget(self.table_orders)
        self.tabs.addTab(tab_orders, "Lịch sử sửa chữa")

        # Tab 3: Hóa đơn & Công nợ
        tab_invoices = QWidget()
        inv_layout = QVBoxLayout(tab_invoices)
        self.table_invoices = DataTable([
            ("ma_hoa_don", "Số HĐ"),
            ("ngay_lap_hd", "Ngày lập"),
            ("bien_so", "Biển số"),
            ("tong_thanh_toan", "Tổng hóa đơn (đ)"),
            ("tong_da_thu", "Đã thanh toán (đ)"),
            ("so_con_no", "Còn nợ (đ)"),
            ("trang_thai_thanh_toan", "Trạng thái"),
        ])
        inv_layout.addWidget(self.table_invoices)
        self.tabs.addTab(tab_invoices, "Hóa đơn & Thanh toán")

        contacts = QWidget()
        contacts_layout = QVBoxLayout(contacts)
        contacts_actions = QHBoxLayout()
        button("Thêm người liên hệ", self.add_contact, contacts_actions, True)
        contacts_actions.addStretch()
        contacts_layout.addLayout(contacts_actions)
        self.table_contacts = DataTable([("ho_ten", "Họ tên"), ("so_dien_thoai", "Điện thoại"), ("email", "Email")])
        contacts_layout.addWidget(self.table_contacts)
        self.tabs.addTab(contacts, "Người liên hệ")

        layout.addWidget(self.tabs, 1)

        # Nút đóng
        btn_bar = QHBoxLayout()
        btn_bar.addStretch()
        button("Đóng", self.accept, btn_bar)
        layout.addLayout(btn_bar)

        # Nạp dữ liệu
        self.load_data()

    def load_data(self):
        self.table_contacts.fill(self.ctrl.customer_contacts(self.ma_kh))
        # Nạp danh sách xe của khách
        try:
            all_cars = self.ctrl.catalog("xe")
            customer_cars = [c for c in all_cars if c.get("ma_kh") == self.ma_kh]
            self.table_cars.fill(customer_cars)
            self.kpi_cars.setText(f"{len(customer_cars)} xe")
        except Exception:
            customer_cars = []

        # Nạp lịch sử sửa chữa
        try:
            all_orders = self.ctrl.orders()
            customer_orders = [o for o in all_orders if o.get("ma_kh") == self.ma_kh]
            self.table_orders.fill(customer_orders)
            if customer_orders:
                latest = customer_orders[0].get("ngay_tiep_nhan")
                self.kpi_last_visit.setText(display(latest))
        except Exception:
            customer_orders = []

        # Nạp hóa đơn & tính công nợ
        try:
            all_invoices = self.ctrl.invoices()
            customer_invoices = [i for i in all_invoices if i.get("ma_kh") == self.ma_kh]
            self.table_invoices.fill(customer_invoices)

            total_spent = sum(i.get("tong_thanh_toan", 0) for i in customer_invoices)
            total_debt = sum(i.get("so_con_no", 0) for i in customer_invoices)

            self.kpi_total_spent.setText(f"{display(total_spent)} đ")
            self.kpi_debt.setText(f"{display(total_debt)} đ")
            if total_debt > 0:
                self.kpi_debt.setStyleSheet("font-size: 15pt; font-weight: bold; color: #b42318;")
        except Exception:
            pass

    def _receive_selected_car(self):
        try:
            car = self.table_cars.selected()
            if self.on_receive_car:
                self.accept()
                self.on_receive_car(car.get("bien_so"))
        except Exception as exc:
            from views.widgets import show_error
            show_error(self, exc)

    def add_contact(self):
        form = FormDialog(self,"Thêm người liên hệ", [("name","Họ tên","text",True),
            ("phone","Điện thoại","phone",False),("email","Email","email",False)],
            lambda d: self.ctrl.add_customer_contact(self.ma_kh,d["name"],d["phone"],d["email"]))
        if form.exec_() == QDialog.Accepted:
            self.table_contacts.fill(self.ctrl.customer_contacts(self.ma_kh))
