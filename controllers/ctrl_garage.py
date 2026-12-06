"""Kiểm tra đầu vào, quyền của phiên đăng nhập rồi gọi DAO."""
import re
from pathlib import PurePath
import unicodedata
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation

import bcrypt

from config import ODO_MAX_KM, ODO_WARNING_KM
from dao.dao_garage import DaoGarage
from errors import LoiNghiepVu, XacNhanODOCao
from formatting import format_number
from models.danh_muc import CATALOGS, MAU_SAC_OPTIONS
from models.repair_detail import FUEL_LEVELS, INTAKE_DAMAGE, MAX_ODOMETER_KM
from models.trang_thai import PhuongThucThanhToan, TrangThaiLichHen as LH, VaiTro as V


def _title_viet(s: str) -> str:
    """Viết hoa chữ đầu mỗi từ trong chuỗi tiếng Việt."""
    return " ".join(w.capitalize() for w in s.split())


def _accent_insensitive(value):
    decomposed = unicodedata.normalize("NFD", value.casefold().replace("đ", "d"))
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn")


def number(value, label, positive=False, integer=False, maximum=9999999999):
    try:
        result = Decimal(str(value))
        if not result.is_finite() or result < 0 or result > maximum:
            raise ValueError
        if positive and result <= 0:
            raise ValueError
        if integer and result != result.to_integral_value():
            raise ValueError
        if not integer and result != result.quantize(Decimal("0.01")):
            raise ValueError
    except (InvalidOperation, ValueError, TypeError):
        raise LoiNghiepVu(f"{label} không hợp lệ.") from None
    return int(result) if integer else result


def text(value, label, required=True, length=255):
    value = str(value or "").strip()
    if required and not value:
        raise LoiNghiepVu(f"Vui lòng nhập {label.lower()}.")
    if len(value) > length:
        raise LoiNghiepVu(f"{label} tối đa {length} ký tự.")
    return value


def phone(value):
    value = re.sub(r"[\s().-]", "", str(value or ""))
    if not re.fullmatch(r"\+?\d{9,14}", value):
        raise LoiNghiepVu("Số điện thoại phải có từ 9 đến 14 chữ số.")
    return value


def email(value):
    value = text(value, "Email", False, 100)
    if value and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
        raise LoiNghiepVu("Email không đúng định dạng.")
    return value or None


class CtrlGarage:
    def __init__(self, phien, dao=None):
        self.phien = phien
        self._dao = dao or DaoGarage()

    def allowed(self, *roles):
        return self.phien.ten_vai_tro == V.CHU_GARAGE or self.phien.ten_vai_tro in roles

    def check(self, *roles):
        if not self._dao.session_valid(self.phien):
            raise LoiNghiepVu("Phiên đăng nhập đã bị vô hiệu hóa hoặc thay đổi quyền. Vui lòng đăng nhập lại.")
        if roles and not self.allowed(*roles):
            raise LoiNghiepVu("Bạn không có quyền thực hiện chức năng này.")

    def catalog(self, name):
        roles = {"khach_hang": (V.TIEP_NHAN,), "xe": (V.TIEP_NHAN,),
                 "hang_xe": (V.TIEP_NHAN,), "dich_vu": (V.TIEP_NHAN, V.KY_THUAT_VIEN),
                 "phu_tung": (V.NHAN_VIEN_KHO, V.TIEP_NHAN, V.KY_THUAT_VIEN), "nha_cung_cap": (V.NHAN_VIEN_KHO,)}
        if name not in roles:
            raise LoiNghiepVu("Danh mục không hợp lệ.")
        self.check(*roles[name])
        return self._dao.catalog(name)

    def save_catalog(self, name, data, key=None):
        self.check(*( (V.TIEP_NHAN,) if name in ("khach_hang", "xe", "hang_xe") else
                      (V.NHAN_VIEN_KHO,) if name in ("phu_tung", "nha_cung_cap") else (V.CHU_GARAGE,) ))
        if name not in CATALOGS:
            raise LoiNghiepVu("Danh mục không hợp lệ.")
        clean = {}
        for field, label, kind, required in CATALOGS[name]["fields"]:
            value = data.get(field)
            if kind == "bool":
                clean[field] = bool(value)
            elif kind == "phone":
                clean[field] = phone(value) if required or str(value or "").strip() else None
            elif kind == "customer_type":
                clean[field] = value or "Cá nhân"
                if clean[field] not in {"Cá nhân", "Doanh nghiệp"}:
                    raise LoiNghiepVu("Loại khách hàng không hợp lệ.")
            elif kind == "email":
                clean[field] = email(value)
            elif kind == "optional_date":
                try:
                    clean[field] = value if type(value) is date else datetime.strptime(value, "%d/%m/%Y").date() if value else None
                except (ValueError, TypeError):
                    raise LoiNghiepVu(f"{label} không hợp lệ.") from None
            elif field == "so_khung":
                vin = re.sub(r"[\s-]+", "", str(value or "")).upper()
                if vin and not re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", vin):
                    previous = next((r.get("so_khung") for r in self._dao.catalog("xe") if r["bien_so"] == key), None) if key else None
                    if vin != re.sub(r"[\s-]+", "", previous or "").upper():
                        raise LoiNghiepVu("Số khung VIN phải có 17 ký tự và không chứa I, O hoặc Q.")
                clean[field] = text(vin, label, False, 50) or None
            elif kind == "plate":
                clean[field] = self.plate_text(value)
            elif kind == "year":
                clean[field] = number(value, label, integer=True, maximum=date.today().year+1) if value not in (None, "", 0) else None
                if clean[field] is not None and clean[field] < 1900:
                    raise LoiNghiepVu("Năm sản xuất phải từ 1900 đến 2100.")
            elif kind in ("int", "money", "hours"):
                clean[field] = (None if not required and value in (None, "", 0) else number(
                    value, label, positive=kind == "hours", integer=kind == "int", maximum=99.9 if kind == "hours" else 999999999))
            elif kind in ("khach_hang", "hang_xe"):
                clean[field] = number(value, label, positive=True, integer=True, maximum=2147483647)
            elif kind == "color":
                v = text(value, label, False, 30)
                normalized = _accent_insensitive(v)
                v = next((option for option in MAU_SAC_OPTIONS if _accent_insensitive(option) == normalized), v)
                clean[field] = v or None
            elif kind == "part_unit":
                unit = text(value, label, length=30).casefold()
                clean[field] = {"cai": "cái", "lit": "lít", "chiec": "chiếc", "cap": "cặp", "hop": "hộp", "cuon": "cuộn"}.get(unit, unit)
            elif field == "ten_phu_tung":
                part_name = " ".join(text(value, label, length=150).split())
                clean[field] = {"lop": "Lốp", "vo lang": "Vô lăng"}.get(part_name.casefold(), part_name[:1].upper() + part_name[1:])
            else:
                limit = 20 if field == "ma_so_thue" else 100 if field in ("ho_ten", "doi_xe", "nguoi_lien_he") else 50 if field in ("ten_hang_xe", "xuat_xu", "so_khung", "so_may") else 150 if field.startswith("ten_") else 255
                v = text(value, label, required, limit) or None
                if name == "khach_hang" and field in ("ho_ten", "dia_chi") and v:
                    invalid = (len(v.split()) < 2 if field == "ho_ten" else
                               _accent_insensitive(v) in {"abc", "abcde", "test", "xxx", "khong co"})
                    if invalid and (not key or not data.get("_original") or data["_original"].get(field) != v):
                        raise LoiNghiepVu("Nhập họ và tên đầy đủ." if field == "ho_ten" else "Nhập địa chỉ có nghĩa hoặc để trống.")
                # Tự viết hoa chữ đầu cho tên và địa chỉ
                if field in ("ho_ten", "dia_chi", "ten_hang_xe", "ten_ncc") and v:
                    v = _title_viet(v)
                clean[field] = v
        return self._dao.save_catalog(name, clean, key, actor=self.phien.ma_nv, original=data.get("_original"))

    def options(self, name):
        self.check(V.CHU_GARAGE) if name == "vai_tro" else self.check()
        if name not in ("khach_hang", "hang_xe", "xe", "dich_vu", "phu_tung", "nha_cung_cap", "ktv", "vai_tro"):
            raise LoiNghiepVu("Danh mục lựa chọn không hợp lệ.")
        return self._dao.options(name)

    @staticmethod
    def _booking_data(bien_so, ma_khach_hang, ten_khach, so_dien_thoai, ngay_hen, gio_hen,
                      noi_dung_yeu_cau, ma_ktv_phu_trach=None, trang_thai=LH.CHO_XAC_NHAN.value):
        if type(ngay_hen) is not date or type(gio_hen) is not time:
            raise LoiNghiepVu("Ngày và giờ hẹn không hợp lệ.")
        if trang_thai not in (LH.CHO_XAC_NHAN.value, LH.DA_XAC_NHAN.value):
            raise LoiNghiepVu("Trạng thái lịch hẹn không hợp lệ.")
        return {
            "bien_so": CtrlGarage.plate_text(bien_so) if str(bien_so or "").strip() else None,
            "ma_khach_hang": None if ma_khach_hang in (None, "") else number(
                ma_khach_hang, "Khách hàng", positive=True, integer=True, maximum=2147483647),
            "ten_khach": text(ten_khach, "Tên khách", length=100),
            "so_dien_thoai": phone(so_dien_thoai),
            "ngay_hen": ngay_hen,
            "gio_hen": gio_hen.replace(second=0, microsecond=0),
            "noi_dung_yeu_cau": text(noi_dung_yeu_cau, "Nội dung yêu cầu", length=4000),
            "ma_ktv_phu_trach": None if ma_ktv_phu_trach in (None, "") else number(
                ma_ktv_phu_trach, "Kỹ thuật viên", positive=True, integer=True, maximum=2147483647),
            "trang_thai": trang_thai,
        }

    def tao_lich_hen(self, bien_so, ma_khach_hang, ten_khach, so_dien_thoai, ngay_hen, gio_hen,
                     noi_dung_yeu_cau, ma_ktv_phu_trach=None, trang_thai=LH.CHO_XAC_NHAN.value):
        self.check(V.TIEP_NHAN)
        return self._dao.tao_lich_hen(self._booking_data(
            bien_so, ma_khach_hang, ten_khach, so_dien_thoai, ngay_hen, gio_hen,
            noi_dung_yeu_cau, ma_ktv_phu_trach, trang_thai))

    def cap_nhat_lich_hen(self, ma_lich_hen, bien_so, ma_khach_hang, ten_khach, so_dien_thoai,
                          ngay_hen, gio_hen, noi_dung_yeu_cau, ma_ktv_phu_trach=None,
                          trang_thai=LH.CHO_XAC_NHAN.value):
        self.check(V.TIEP_NHAN)
        booking_id = number(ma_lich_hen, "Mã lịch hẹn", positive=True, integer=True, maximum=9223372036854775807)
        self._dao.cap_nhat_lich_hen(booking_id, self._booking_data(
            bien_so, ma_khach_hang, ten_khach, so_dien_thoai, ngay_hen, gio_hen,
            noi_dung_yeu_cau, ma_ktv_phu_trach, trang_thai))

    def huy_lich_hen(self, ma_lich_hen):
        self.check(V.TIEP_NHAN)
        self._dao.huy_lich_hen(number(
            ma_lich_hen, "Mã lịch hẹn", positive=True, integer=True, maximum=9223372036854775807))

    def lay_danh_sach_lich_hen(self, ngay=None, trang_thai=None):
        self.check(V.TIEP_NHAN)
        if ngay is not None and type(ngay) is not date:
            raise LoiNghiepVu("Ngày lọc lịch hẹn không hợp lệ.")
        if trang_thai in ("", None):
            trang_thai = None
        elif trang_thai not in {state.value for state in LH}:
            raise LoiNghiepVu("Trạng thái lọc lịch hẹn không hợp lệ.")
        return self._dao.lay_danh_sach_lich_hen(ngay, trang_thai)

    def lay_lich_hen(self, ma_lich_hen):
        self.check(V.TIEP_NHAN)
        return self._dao.lay_lich_hen(number(
            ma_lich_hen, "Mã lịch hẹn", positive=True, integer=True, maximum=9223372036854775807))

    def orders(self):
        self.check()
        return self._dao.orders()

    def detail(self, order_id):
        self.check()
        return self._dao.detail(order_id)

    def last_odo(self, bien_so):
        """Trả về mốc ODO đã ghi của xe, gồm cả số lúc bàn giao."""
        self.check()
        return self._dao.last_odo(bien_so)

    def _prepare_intake(self, plate, odo, condition, fuel_level=None, exterior="", assets="", due_date=None,
                        images="", *, confirmed=False, odo_confirmed=False, inspection=None):
        if due_date is not None and (not isinstance(due_date, datetime) or due_date.tzinfo is not None):
            raise LoiNghiepVu("Thời điểm hẹn giao không hợp lệ.")
        odo = number(odo, "ODO", positive=True, integer=True, maximum=min(MAX_ODOMETER_KM, ODO_MAX_KM))
        note = text(condition, "Tình trạng ban đầu", length=4000)
        normalized_note = "".join(char for char in note.casefold() if char.isalnum())
        if len(normalized_note) < 5 or len(set(normalized_note)) < 2 or normalized_note in {"abcde", "12345", "qwerty", "asdfg"}:
            raise LoiNghiepVu("Mô tả tình trạng bằng ít nhất 5 ký tự có nghĩa.")
        if fuel_level not in FUEL_LEVELS:
            raise LoiNghiepVu("Vui lòng chọn mức nhiên liệu thực tế.")
        if odo > ODO_WARNING_KM and not odo_confirmed:
            raise XacNhanODOCao(f"ODO {format_number(odo)} km vượt ngưỡng kiểm tra. Bạn đã đối chiếu đồng hồ xe?")
        intake = dict(inspection or {})
        signature = intake.get("signature")
        if signature is not None and (not isinstance(signature, bytes) or len(signature)>1048576 or not signature.startswith(b"\x89PNG\r\n\x1a\n")):
            raise LoiNghiepVu("Ảnh chữ ký phải là PNG tối đa 1 MB.")
        files = intake.get("photos", ())
        if len(files)>5 or any(mime not in {"image/jpeg", "image/png", "image/webp"} or not isinstance(content, bytes)
            or not 0<len(content)<=30*1024*1024 for _,mime,content in files) or sum(len(content) for _,_,content in files)>60*1024*1024:
            raise LoiNghiepVu("Ảnh tiếp nhận phải đúng định dạng, tối đa 5 ảnh và 60 MB tổng.")
        intake["photos"] = [(text(PurePath(name).name,"Tên ảnh"),mime,content) for name,mime,content in files]
        intake["driver"] = text(intake.get("driver"), "Người mang xe", False, 100) or None
        intake["keys"] = number(intake["keys"], "Số chìa khóa", integer=True, maximum=100) if intake.get("keys") is not None else None
        intake["damage"] = [item for item in INTAKE_DAMAGE if item in intake.get("damage", ())]
        return {
            "plate": text(plate, "Biển số"), "odo": odo, "condition": note, "fuel_level": fuel_level,
            "exterior": exterior, "assets": assets, "due_date": due_date, "images": images,
            "confirmed": confirmed, "inspection": intake,
        }

    def receive(self, plate, odo, condition, fuel_level=None, exterior="", assets="", due_date=None, images="", *,
                confirmed=False, odo_confirmed=False, inspection=None):
        self.check(V.TIEP_NHAN)
        clean = self._prepare_intake(plate, odo, condition, fuel_level, exterior, assets, due_date, images,
                                     confirmed=confirmed, odo_confirmed=odo_confirmed, inspection=inspection)
        return self._dao.receive(clean.pop("plate"), clean.pop("odo"), clean.pop("condition"),
                                 self.phien.ma_nv, **clean)

    def tiep_nhan_tu_lich_hen(self, ma_lich_hen, odo, condition, fuel_level=None, exterior="", assets="",
                              due_date=None, images="", *, confirmed=False, odo_confirmed=False, inspection=None):
        self.check(V.TIEP_NHAN)
        booking_id = number(ma_lich_hen, "Mã lịch hẹn", positive=True, integer=True, maximum=9223372036854775807)
        booking = self._dao.lay_lich_hen(booking_id)
        clean = self._prepare_intake(booking["bien_so"], odo, condition, fuel_level, exterior, assets,
                                     due_date, images, confirmed=confirmed, odo_confirmed=odo_confirmed,
                                     inspection=inspection)
        clean.pop("plate")
        return self._dao.tiep_nhan_tu_lich_hen(booking_id, clean.pop("odo"), clean.pop("condition"),
                                               self.phien.ma_nv, **clean)

    def change_plate(self, old, new, reason):
        self.check(V.CHU_GARAGE)
        self._dao.change_plate(old, self.plate_text(new), text(reason, "Lý do đổi biển số", length=2000), self.phien.ma_nv)

    def customer_contacts(self, customer):
        self.check(V.TIEP_NHAN)
        return self._dao.customer_contacts(customer)

    def add_customer_contact(self, customer, name, contact_phone, contact_email):
        self.check(V.TIEP_NHAN)
        self._dao.add_customer_contact(customer,text(name,"Tên liên hệ",length=100),
            phone(contact_phone) if contact_phone else None,email(contact_email))

    def merge_customer(self, source, target, reason):
        self.check(V.CHU_GARAGE)
        self._dao.merge_customer(source,target,text(reason,"Lý do gộp khách",length=2000),self.phien.ma_nv)

    @staticmethod
    def plate_text(value):
        value = re.sub(r"\s", "", text(value, "Biển số")).upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{3,19}", value) or len(re.sub(r"[.\-]", "", value)) < 4:
            raise LoiNghiepVu("Biển số phải có ít nhất 4 chữ hoặc số, tối đa 20 ký tự cả dấu.")
        return value

    def diagnosis(self, order_id, value):
        self.check(V.TIEP_NHAN, V.KY_THUAT_VIEN)
        self._dao.diagnosis(order_id, text(value, "Chẩn đoán", length=4000))

    def add_quote(self, order_id, kind, item_id, qty, merge=False, additional=False):
        self.check(V.TIEP_NHAN)
        if kind not in ("service", "part"):
            raise LoiNghiepVu("Loại hạng mục không hợp lệ.")
        self._dao.add_quote(order_id, kind, number(item_id, "Hạng mục", True, True, 2147483647),
            number(qty, "Số lượng", True, True, 9999), self.phien.ma_nv, merge=merge, additional=additional)

    def remove_quote(self, order_id, kind, line_id):
        self.check(V.TIEP_NHAN)
        if kind not in ("service", "part"):
            raise LoiNghiepVu("Loại hạng mục không hợp lệ.")
        self._dao.remove_quote(order_id, kind, line_id)

    def quote_action(self, order_id, action, note=""):
        self.check(V.TIEP_NHAN)
        if action not in ("send", "edit", "approve", "cancel", "reject_supplement", "customer_reject"):
            raise LoiNghiepVu("Thao tác báo giá không hợp lệ.")
        if action in ("cancel", "reject_supplement", "customer_reject"):
            note = text(note, "Lý do", length=2000)
        self._dao.quote_action(order_id, action, self.phien.ma_nv, note)

    def save_quote_version(self, order_id, note=""):
        self.check(V.TIEP_NHAN)
        return self._dao.save_quote_version(order_id, self.phien.ma_nv, note)

    def quote_versions(self, order_id):
        self.check(V.TIEP_NHAN, V.KY_THUAT_VIEN, V.NHAN_VIEN_KHO, V.CHU_GARAGE)
        return self._dao.quote_versions(order_id)

    def car_history_summary(self, bien_so):
        self.check(V.TIEP_NHAN, V.KY_THUAT_VIEN, V.CHU_GARAGE)
        return self._dao.car_history_summary(bien_so)

    def task_action(self, order_id, line_id, action, technician=None):
        self.check(V.TIEP_NHAN) if action == "assign" else self.check(V.KY_THUAT_VIEN)
        if action not in ("assign", "start", "complete"):
            raise LoiNghiepVu("Thao tác công việc không hợp lệ.")
        self._dao.task_action(order_id, line_id, action, self.phien.ma_nv, technician, self.phien.ten_vai_tro == V.CHU_GARAGE)

    def repair_action(self, order_id, action, checks=None, note="", evidence=()):
        self.check(V.KY_THUAT_VIEN)
        if action not in ("wait", "resume", "finish"):
            raise LoiNghiepVu("Thao tác sửa chữa không hợp lệ.")
        formats = {"image/png", "image/jpeg", "image/webp", "video/mp4", "video/webm"}
        if not isinstance(evidence, (list, tuple)) or len(evidence)>5:
            raise LoiNghiepVu("Tối đa 5 tệp bằng chứng trên một phiếu.")
        files = []
        for name, mime, content in evidence:
            if mime not in formats or not isinstance(content, bytes) or not 0<len(content)<=30*1024*1024:
                raise LoiNghiepVu("Tệp bằng chứng cần đúng định dạng và tối đa 30 MB mỗi tệp.")
            files.append((text(PurePath(name.replace("\\", "/")).name, "Tên tệp", length=255), mime, content))
        if sum(len(content) for _, _, content in files)>60*1024*1024:
            raise LoiNghiepVu("Tổng dung lượng bằng chứng tối đa là 60 MB.")
        self._dao.repair_action(order_id, action, self.phien.ma_nv, checks,
            text(note, "Ghi chú nghiệm thu", False, 2000), files)

    def wait_for_parts(self, order_id, parts, eta):
        self.check(V.KY_THUAT_VIEN, V.NHAN_VIEN_KHO)
        ids = {number(part, "Phụ tùng thiếu", True, True, 2147483647) for part in parts}
        if not ids or not isinstance(eta, datetime) or eta.tzinfo is not None:
            raise LoiNghiepVu("Cần chọn phụ tùng thiếu và giờ dự kiến hàng về.")
        self._dao.wait_for_parts(order_id, ids, eta, self.phien.ma_nv)

    def pending_parts(self):
        self.check(V.NHAN_VIEN_KHO)
        return self._dao.pending_parts()

    def parts_requests(self):
        self.check(V.NHAN_VIEN_KHO)
        return self._dao.parts_requests()

    def last_purchase_price(self, supplier, part):
        self.check(V.NHAN_VIEN_KHO)
        return self._dao.last_purchase_price(supplier, part)

    def stop_order(self, order_id, note, charges, returns, confirmed):
        self.check(V.CHU_GARAGE)
        if not confirmed:
            raise LoiNghiepVu("Cần xác nhận tiền công và vật tư đối chiếu trước khi dừng.")
        clean_charges = {key: number(amount, "Tiền công chốt") for key, amount in charges.items()}
        clean_returns = {key: number(qty, "Số lượng hoàn", integer=True, maximum=2147483647)
                         for key, qty in returns.items()}
        self._dao.stop_order(order_id, text(note, "Lý do dừng sửa", length=2000),
                             clean_charges, clean_returns, self.phien.ma_nv)

    def purchase(self, supplier, part, qty, price, note=""):
        return self.purchase_many(supplier, [(part, qty, price)], note)

    def purchase_many(self, supplier, lines, note="", *, paid=0, request=None):
        self.check(V.NHAN_VIEN_KHO)
        clean = [(number(part, "Phụ tùng", True, True, 2147483647),
                  number(qty, "Số lượng", True, True, 999999),
                  number(price, "Đơn giá nhập", maximum=999999999)) for part, qty, price in lines]
        if not clean or len({part for part, _, _ in clean}) != len(clean):
            raise LoiNghiepVu("Phiếu cần ít nhất một dòng và mỗi loại phụ tùng chỉ xuất hiện một lần.")
        if sum(qty * price for _, qty, price in clean) > Decimal("9999999999.99"):
            raise LoiNghiepVu("Tổng phiếu nhập vượt giới hạn lưu trữ.")
        return self._dao.purchase_many(number(supplier, "Nhà cung cấp", True, True, 2147483647),
            clean, text(note, "Ghi chú", False, 2000), self.phien.ma_nv, number(paid, "Số tiền đã trả"), request)

    def purchases(self):
        self.check(V.NHAN_VIEN_KHO)
        return self._dao.purchases()

    def purchase_summary(self, supplier=None):
        self.check(V.NHAN_VIEN_KHO)
        return self._dao.purchase_summary(supplier)

    def purchase_detail(self, receipt):
        self.check(V.NHAN_VIEN_KHO)
        return self._dao.purchase_detail(receipt)

    def update_purchase_payment(self, receipt, paid):
        self.check(V.CHU_GARAGE)
        self._dao.update_purchase_payment(receipt, number(paid, "Số tiền đã trả"), self.phien.ma_nv)

    def cancel_purchase(self, receipt, reason):
        self.check(V.CHU_GARAGE)
        self._dao.cancel_purchase(receipt, text(reason, "Lý do hủy", length=2000), self.phien.ma_nv)

    def update_parts_request(self, request, action, supplier=None, reason=""):
        self.check(V.NHAN_VIEN_KHO)
        if action not in ("order", "ready", "cancel"):
            raise LoiNghiepVu("Thao tác yêu cầu phụ tùng không hợp lệ.")
        self._dao.update_parts_request(request, action, self.phien.ma_nv, supplier,
                                       text(reason, "Lý do hủy", action == "cancel", 2000))

    def stock_count(self, part, expected, actual, note, opening_cost=None):
        self.check(V.CHU_GARAGE)
        self._dao.stock_count(part, number(expected, "Tồn trước", integer=True, maximum=2147483647),
            number(actual, "Tồn thực tế", integer=True, maximum=2147483647),
            text(note, "Lý do kiểm kê", length=2000),
            None if opening_cost is None else number(opening_cost, "Giá vốn mở sổ", maximum=999999999),
            self.phien.ma_nv)

    def stock_history(self):
        self.check(V.NHAN_VIEN_KHO)
        return self._dao.stock_history()

    def issue(self, order_id, quote_id, qty):
        self.check(V.NHAN_VIEN_KHO)
        self._dao.issue(order_id, quote_id, number(qty, "Số lượng xuất", True, True, 999999), self.phien.ma_nv)

    def issue_all(self, order_id):
        self.check(V.NHAN_VIEN_KHO)
        return self._dao.issue_all(order_id, self.phien.ma_nv)

    def return_part(self, order_id, issue_id, qty, note):
        self.check(V.NHAN_VIEN_KHO)
        self._dao.return_part(order_id, issue_id, number(qty, "Số lượng hoàn trả", True, True, 999999), text(note, "Lý do hoàn trả", length=2000), self.phien.ma_nv)

    def invoices(self):
        self.check(V.TIEP_NHAN)
        return self._dao.invoices()

    def invoice(self, order_id, discount, tax=None):
        self.check(V.TIEP_NHAN)
        return self._dao.invoice(order_id, number(discount, "Giảm giá"),
            None if tax is None else number(tax, "Thuế suất", maximum=100), self.phien.ma_nv)

    def invoice_settings(self):
        self.check(V.TIEP_NHAN)
        return self._dao.invoice_settings()

    def save_invoice_settings(self, vat, threshold):
        self.check(V.CHU_GARAGE)
        self._dao.save_invoice_settings(number(vat, "VAT mặc định", maximum=100),
            number(threshold, "Ngưỡng giảm giá", maximum=100), self.phien.ma_nv)

    def save_labor_rate(self, rate):
        self.check(V.CHU_GARAGE)
        self._dao.save_labor_rate(number(rate, "Đơn giá giờ thợ", maximum=9999999999), self.phien.ma_nv)

    def log_export(self, catalog, count):
        self.check(V.CHU_GARAGE)
        self._dao.log_export(catalog, count, self.phien.ma_nv)

    def reconcile_cash(self, day, counted):
        self.check(V.CHU_GARAGE)
        return self._dao.reconcile_cash(day,number(counted,"Tiền kiểm đếm"),self.phien.ma_nv)

    def request_discount(self, order_id, amount, tax, note):
        self.check(V.TIEP_NHAN)
        self._dao.request_discount(order_id, number(amount, "Tiền giảm", True),
            number(tax, "Thuế suất", maximum=100), text(note, "Lý do giảm giá", length=2000), self.phien.ma_nv)

    def approve_discount(self, order_id, request_id):
        self.check(V.CHU_GARAGE)
        self._dao.approve_discount(order_id, request_id, self.phien.ma_nv)

    def payments(self, invoice_id):
        self.check(V.TIEP_NHAN)
        return self._dao.payments(invoice_id)

    def pay(self, invoice_id, amount, method, note=""):
        self.check(V.TIEP_NHAN)
        if method not in {option.value for option in PhuongThucThanhToan}:
            raise LoiNghiepVu("Phương thức thanh toán không hợp lệ.")
        self._dao.pay(invoice_id, number(amount, "Số tiền thu", True), method, text(note, "Ghi chú", False, 2000), self.phien.ma_nv)

    def deliver_debt(self, invoice_id, note):
        self.check(V.CHU_GARAGE)
        self._dao.deliver_debt(invoice_id, self.phien.ma_nv, text(note, "Lý do đồng ý cho nợ", length=2000))

    def handover(self, order_id, recipient, odo, signature=None, maintenance_months=6):
        self.check(V.TIEP_NHAN)
        if signature is not None and (not isinstance(signature, bytes) or len(signature)>1048576
                                      or not signature.startswith(b"\x89PNG\r\n\x1a\n")):
            raise LoiNghiepVu("Chữ ký nhận xe phải là ảnh PNG tối đa 1 MB.")
        if maintenance_months not in (3, 6):
            raise LoiNghiepVu("Chu kỳ bảo dưỡng phải là 3 hoặc 6 tháng.")
        self._dao.handover(order_id, text(recipient, "Người nhận xe", length=100),
                           number(odo, "ODO ra", integer=True, maximum=MAX_ODOMETER_KM), self.phien.ma_nv,
                           signature, maintenance_months)

    def set_due_date(self, invoice_id, due):
        self.check(V.TIEP_NHAN)
        if due is not None and type(due) is not date:
            raise LoiNghiepVu("Ngày hẹn trả không hợp lệ.")
        self._dao.set_due_date(invoice_id, due)

    def repair_clock(self):
        self.check()
        return self._dao.repair_clock()

    def set_handover_schedule(self, order_id, due, priority, confirmed=False):
        self.check(V.TIEP_NHAN)
        if due is not None and (not isinstance(due, datetime) or due.tzinfo is not None):
            raise LoiNghiepVu("Thời điểm hẹn giao không hợp lệ.")
        self._dao.set_handover_schedule(order_id, due, number(priority, "Mức ưu tiên", integer=True, maximum=2), confirmed)

    def warranty(self, order_id, kind, line, months, km):
        self.check(V.TIEP_NHAN)
        if kind not in ("service", "part"):
            raise LoiNghiepVu("Loại hạng mục bảo hành không hợp lệ.")
        self._dao.warranty(order_id, kind, line,
            number(months, "Số tháng", integer=True, maximum=120) or None,
            number(km, "Số km", integer=True, maximum=1000000) or None)

    def attachment(self, order_id, evidence_id=None):
        self.check()
        return self._dao.attachment(order_id, evidence_id)

    def users(self):
        self.check(V.CHU_GARAGE)
        return self._dao.users()

    def save_user(self, data, password, user_id=None):
        self.check(V.CHU_GARAGE)
        clean = {"ho_ten": text(data.get("ho_ten"), "Họ tên", length=100),
                 "so_dien_thoai": phone(data.get("so_dien_thoai")),
                 "email": email(data.get("email")),
                 "ma_vai_tro": number(data.get("ma_vai_tro"), "Vai trò", True, True),
                 "ten_dang_nhap": text(data.get("ten_dang_nhap"), "Tên đăng nhập", length=50),
                 "trang_thai_lam_viec": bool(data.get("trang_thai_lam_viec")),
                 "trang_thai_khoa": bool(data.get("trang_thai_khoa"))}
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,50}", clean["ten_dang_nhap"]):
            raise LoiNghiepVu("Tên đăng nhập cần 3–50 ký tự chữ, số, gạch dưới, chấm hoặc gạch ngang.")
        if user_id is None or password:
            if len(password) < 6 or len(password.encode("utf-8")) > 72:
                raise LoiNghiepVu("Mật khẩu cần ít nhất 6 ký tự và tối đa 72 byte UTF-8.")
            password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode()
        else:
            password_hash = None
        return self._dao.save_user(clean, password_hash, self.phien.ma_nv, user_id)

    def report(self, start, end, comparison_period=None):
        self.check(V.CHU_GARAGE)
        if start > end:
            raise LoiNghiepVu("Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.")
        return self._dao.report(start, end, comparison_period)

    def record_labor_cost(self, invoice_id, amount, note):
        self.check(V.CHU_GARAGE)
        self._dao.record_labor_cost(invoice_id, number(amount, "Chi phí công"),
            text(note, "Căn cứ chi phí công", length=2000), self.phien.ma_nv)

    def report_day(self):
        self.check(V.CHU_GARAGE)
        return self._dao.report_day()
