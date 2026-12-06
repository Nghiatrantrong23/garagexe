import sys

from PyQt5.QtWidgets import QApplication, QMessageBox

from db.migrate import migrate

from views.frm_dang_nhap import FrmDangNhap
from views.main_window import MainWindow
from views.style import STYLE


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setApplicationName("Garage Xe")
    try:
        migrate()
    except Exception as exc:
        message = getattr(getattr(exc, "diag", None), "message_primary", None) or str(exc)
        QMessageBox.critical(None, "Không thể cập nhật cơ sở dữ liệu", message)
        return 1
    frm_dang_nhap = FrmDangNhap()
    cua_so_chinh = {}

    def mo_cua_so_chinh(phien):
        cua_so_chinh["w"] = MainWindow(phien)  # giữ tham chiếu để không bị thu gom
        cua_so_chinh["w"].dang_xuat.connect(dang_xuat)
        cua_so_chinh["w"].show()
        frm_dang_nhap.close()

    def dang_xuat():
        frm_dang_nhap.txt_mat_khau.clear()
        frm_dang_nhap.show()
        cua_so_chinh.pop("w").close()

    frm_dang_nhap.dang_nhap_thanh_cong.connect(mo_cua_so_chinh)
    frm_dang_nhap.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
