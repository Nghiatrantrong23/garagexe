from datetime import datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP
import unicodedata

from models.trang_thai import TrangThaiCongViec as CV, TrangThaiPhieu as P


# ODO lúc nhận và lúc giao đều được lưu bằng PostgreSQL INTEGER.
MAX_ODOMETER_KM = 2_147_483_647
FUEL_LEVELS = ("E (Rỗng)", "1/4 bình", "1/2 bình", "3/4 bình", "F (Đầy bình)")
INTAKE_DAMAGE = ("Trầy xước", "Móp thân vỏ", "Nứt kính", "Hỏng đèn", "Lốp hư hỏng")

SCHEDULABLE = {P.CHO_BAO_GIA, P.CHO_DUYET_BAO_GIA, P.DA_DUYET_BAO_GIA, P.DANG_SUA_CHUA,
               P.CHO_PHU_TUNG, P.CHO_DUYET_BO_SUNG}
MAINTENANCE_CHECKS = [
    ("reset_nhac_bao_duong", "Đã reset đèn nhắc bảo dưỡng"),
    ("kiem_tra_nuoc_mat_dau_phanh", "Đã kiểm tra nước làm mát & dầu phanh"),
]


def needs_maintenance_checks(services):
    for row in services:
        name = unicodedata.normalize("NFD", row["ten_dich_vu"].casefold().replace("đ", "d"))
        name = "".join(char for char in name if unicodedata.category(char) != "Mn")
        if row["da_duyet"] and "bao duong dinh ky" in " ".join(name.split()):
            return True
    return False


def default_delivery(now):
    day = now.date() + timedelta(days=int(now.time() > time(16, 30)))
    return datetime.combine(day, time(17, 30))


def duplicate_services(services):
    counts = {}
    for row in services:
        key = row["ma_dich_vu"]
        name, count = counts.get(key, (row["ten_dich_vu"], 0))
        counts[key] = name, count + 1
    return [name for name, count in counts.values() if count > 1]


def invoice_vat(subtotal, discount, tax):
    return ((subtotal - discount) * tax / Decimal(100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def financial_summary(data):
    billed = data["invoice"]
    priced = billed or data.get("invoice_draft")
    approved = sum((r["thanh_tien"] for r in data["services"] if r["da_duyet"]), Decimal(0))
    approved += sum((r["thanh_tien_du_kien"] for r in data["parts"] if r["da_duyet"]), Decimal(0))
    labor = sum((data["labor"].get(r["ma_ctdv"], 0) for r in data["services"]
                 if r["trang_thai_cong_viec"] == CV.HOAN_THANH or data["stop"]), Decimal(0))
    parts = sum((r["thanh_tien_thuc"] for r in data["used"]), Decimal(0))
    discount = priced["tien_giam_gia"] if priced else Decimal(0)
    vat = priced["thue_vat"] if priced else Decimal(0)
    total = priced["tong_thanh_toan"] if priced else labor + parts
    return {"approved": approved, "labor": labor, "parts": parts, "discount": discount, "vat": vat,
            "total": total, "difference": total - approved}
