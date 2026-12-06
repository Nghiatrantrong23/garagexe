import bcrypt

from dao.dao_tai_khoan import DaoTaiKhoan
from errors import LoiNghiepVu
from models.phien_dang_nhap import PhienDangNhap


class CtrlXacThuc:
    """SD01 - Đăng nhập."""

    def __init__(self, dao_tai_khoan: DaoTaiKhoan | None = None):
        self._dao = dao_tai_khoan or DaoTaiKhoan()

    def dang_nhap(self, ten_dn: str, mat_khau: str) -> PhienDangNhap:
        tai_khoan = self._dao.lay_tai_khoan_theo_ten(ten_dn)

        # Không tìm thấy hoặc sai mật khẩu: dùng chung một thông báo (không lộ tên đăng nhập có tồn tại)
        if tai_khoan is None or not self._kiem_tra_mat_khau_bam(
            mat_khau, tai_khoan["mat_khau_hash"]
        ):
            raise LoiNghiepVu("Sai tên đăng nhập hoặc mật khẩu")

        if tai_khoan["trang_thai_khoa"] or not tai_khoan["trang_thai_lam_viec"]:
            raise LoiNghiepVu("Tài khoản đã bị vô hiệu hóa")

        return PhienDangNhap(
            ma_nv=tai_khoan["ma_nv"],
            ho_ten=tai_khoan["ho_ten"],
            ma_vai_tro=tai_khoan["ma_vai_tro"],
            ten_vai_tro=tai_khoan["ten_vai_tro"],
        )

    def doi_mat_khau(self, phien, mat_khau_cu, mat_khau_moi, xac_nhan):
        account = self._dao.lay_tai_khoan_theo_nhan_vien(phien.ma_nv)
        if account is None or account["ma_vai_tro"] != phien.ma_vai_tro:
            raise LoiNghiepVu("Phiên đăng nhập đã hết hiệu lực.")
        if not self._kiem_tra_mat_khau_bam(mat_khau_cu, account["mat_khau_hash"]):
            raise LoiNghiepVu("Mật khẩu hiện tại không đúng.")
        if mat_khau_moi != xac_nhan:
            raise LoiNghiepVu("Xác nhận mật khẩu mới không khớp.")
        if len(mat_khau_moi) < 6 or len(mat_khau_moi.encode("utf-8")) > 72:
            raise LoiNghiepVu("Mật khẩu mới cần ít nhất 6 ký tự và tối đa 72 byte UTF-8.")
        if mat_khau_cu == mat_khau_moi:
            raise LoiNghiepVu("Hãy chọn mật khẩu mới khác mật khẩu hiện tại.")
        password_hash = bcrypt.hashpw(mat_khau_moi.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        if not self._dao.doi_mat_khau(phien.ma_nv, phien.ma_vai_tro, account["mat_khau_hash"], password_hash):
            raise LoiNghiepVu("Tài khoản đã thay đổi. Vui lòng đăng nhập lại.")

    @staticmethod
    def _kiem_tra_mat_khau_bam(mat_khau: str, mat_khau_bam: str) -> bool:
        try:
            return bcrypt.checkpw(mat_khau.encode("utf-8"), mat_khau_bam.encode("utf-8"))
        except ValueError:  # hash trong DB không hợp lệ
            return False
