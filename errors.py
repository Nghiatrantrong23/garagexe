"""Ngoại lệ nghiệp vụ: Controller ném ra, Form bắt và hiển thị cho người dùng."""


class LoiNghiepVu(Exception):
    """Lỗi do vi phạm quy tắc nghiệp vụ (thông điệp hiển thị được cho người dùng)."""


class XacNhanHenGan(LoiNghiepVu):
    """Giờ hẹn hợp lệ nhưng còn dưới một giờ."""


class XacNhanODOCao(LoiNghiepVu):
    """ODO hợp lệ nhưng vượt ngưỡng cần xác nhận."""
