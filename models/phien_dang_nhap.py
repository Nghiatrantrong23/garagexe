from dataclasses import dataclass


@dataclass(frozen=True)
class PhienDangNhap:
    """Phiên đăng nhập, truyền cho Controller thay vì truyền maNV rời rạc."""
    ma_nv: int
    ho_ten: str
    ma_vai_tro: int
    ten_vai_tro: str

    def la_vai_tro(self, *ten_vai_tro: str) -> bool:
        return self.ten_vai_tro in ten_vai_tro
