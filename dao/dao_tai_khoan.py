from db.connection import giao_dich


class DaoTaiKhoan:
    def lay_tai_khoan_theo_ten(self, ten_dn: str):
        """Trả về dict thông tin tài khoản + vai trò + trạng thái làm việc, hoặc None."""
        with giao_dich() as cur:
            cur.execute(
                """
                SELECT tk.ma_tk, tk.ma_nv, tk.ten_dang_nhap, tk.mat_khau_hash,
                       tk.trang_thai_khoa, tk.ma_vai_tro,
                       vt.ten_vai_tro,
                       nv.ho_ten, nv.trang_thai_lam_viec
                FROM tai_khoan tk
                JOIN vai_tro  vt ON vt.ma_vai_tro = tk.ma_vai_tro
                JOIN nhan_vien nv ON nv.ma_nv     = tk.ma_nv
                WHERE tk.ten_dang_nhap = %s
                """,
                (ten_dn,),
            )
            return cur.fetchone()

    def lay_tai_khoan_theo_nhan_vien(self, ma_nv):
        with giao_dich() as cur:
            cur.execute("""SELECT tk.mat_khau_hash,tk.ma_vai_tro FROM tai_khoan tk JOIN nhan_vien nv USING(ma_nv)
                WHERE tk.ma_nv=%s AND NOT tk.trang_thai_khoa AND nv.trang_thai_lam_viec""", (ma_nv,))
            return cur.fetchone()

    def doi_mat_khau(self, ma_nv, ma_vai_tro, hash_cu, hash_moi):
        with giao_dich() as cur:
            cur.execute("""UPDATE tai_khoan tk SET mat_khau_hash=%s FROM nhan_vien nv
                WHERE tk.ma_nv=nv.ma_nv AND tk.ma_nv=%s AND tk.ma_vai_tro=%s AND tk.mat_khau_hash=%s
                AND NOT tk.trang_thai_khoa AND nv.trang_thai_lam_viec""",
                (hash_moi, ma_nv, ma_vai_tro, hash_cu))
            return cur.rowcount == 1
