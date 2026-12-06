"""Truy vấn và giao dịch nghiệp vụ. Mỗi thao tác ghi là một transaction."""
from contextlib import contextmanager
from decimal import Decimal, ROUND_HALF_UP
import json

import psycopg2
from psycopg2 import sql

from config import BOOKING_SLOT_CAPACITY
from dao.bao_cao import load_report
from dao.repair_workflow import finish_wait, schedule_maintenance, waiting_info
from db.connection import giao_dich
from errors import LoiNghiepVu, XacNhanHenGan
from formatting import format_number
from models.danh_muc import CATALOGS
from models.nghiem_thu import CHECKLIST, OPTIONAL_CHECKLIST
from models.repair_detail import MAINTENANCE_CHECKS, SCHEDULABLE, invoice_vat, needs_maintenance_checks
from models.trang_thai import (PhuongThucThanhToan, TrangThaiLichHen as LH, TrangThaiPhieu as P,
                              TrangThaiTiepNhan as TN, TrangThaiCongViec as CV, TrangThaiHoaDon as HD)


@contextmanager
def transaction():
    try:
        with giao_dich() as cur:
            yield cur
    except psycopg2.errors.UniqueViolation as exc:
        messages = {"uq_phieu_tn_dang_mo": "Xe đang có phiếu tiếp nhận mở.",
                    "uq_xe_bien_so_chuan": "Biển số này đã thuộc một xe khác.",
                    "uq_xe_vin_chuan_hoa": "Số khung/VIN đã thuộc một xe khác.",
                    "uq_dich_vu_phieu": "Dịch vụ này đã có trong phiếu.",
                    "uq_lich_hen_ktv_khung_gio": "Kỹ thuật viên đã có lịch trong khung giờ này."}
        message = messages.get(exc.diag.constraint_name,
            "Thông tin đã tồn tại (biển số, số điện thoại, tài khoản hoặc hóa đơn).")
        raise LoiNghiepVu(message) from exc
    except psycopg2.errors.ForeignKeyViolation as exc:
        raise LoiNghiepVu("Dữ liệu liên quan không còn tồn tại. Vui lòng tải lại danh sách.") from exc
    except (psycopg2.errors.CheckViolation, psycopg2.errors.StringDataRightTruncation) as exc:
        raise LoiNghiepVu("Dữ liệu không hợp lệ hoặc vượt độ dài cho phép.") from exc
    except psycopg2.errors.RaiseException as exc:
        raise LoiNghiepVu(exc.diag.message_primary) from exc


def one(cur, query, params=()):
    cur.execute(query, params)
    row = cur.fetchone()
    if row is None:
        raise LoiNghiepVu("Không tìm thấy dữ liệu. Vui lòng tải lại.")
    return row


def require(condition, message):
    if not condition:
        raise LoiNghiepVu(message)


class DaoGarage:
    def session_valid(self, phien):
        with transaction() as cur:
            cur.execute("""SELECT 1 FROM tai_khoan tk JOIN nhan_vien nv USING(ma_nv)
                JOIN vai_tro vt USING(ma_vai_tro) WHERE tk.ma_nv=%s
                AND vt.ten_vai_tro=%s AND NOT tk.trang_thai_khoa AND nv.trang_thai_lam_viec""",
                        (phien.ma_nv, phien.ten_vai_tro))
            return cur.fetchone() is not None

    def catalog(self, name):
        spec = CATALOGS[name]
        # Sắp xếp mặc định theo tên thay vì key kỹ thuật
        order_map = {
            "khach_hang": "ho_ten",
            "xe": "bien_so",
            "hang_xe": "ten_hang_xe",
            "dich_vu": "ten_dich_vu",
            "phu_tung": "ten_phu_tung",
            "nha_cung_cap": "ten_ncc",
        }
        order_col = order_map.get(name, spec["key"])
        with transaction() as cur:
            if name == "xe":
                cur.execute("""SELECT x.*,k.ho_ten AS chu_xe,k.so_dien_thoai,h.ten_hang_xe,
                    EXISTS(SELECT 1 FROM phieu_tiep_nhan t WHERE t.bien_so=x.bien_so AND t.trang_thai_tn<>%s) AS trong_xuong,
                    (SELECT MAX(GREATEST(t.so_odo,g.odo_ra)) FROM phieu_tiep_nhan t
                     LEFT JOIN phieu_sua_chua p USING(ma_phieu_tn) LEFT JOIN giao_xe g USING(ma_psc)
                     WHERE t.bien_so=x.bien_so) AS so_odo
                    FROM xe x JOIN khach_hang k USING(ma_kh) JOIN hang_xe h USING(ma_hang_xe) ORDER BY x.bien_so""", (TN.DA_DONG.value,))
                return cur.fetchall()
            source = "v_nha_cung_cap_nhap" if name == "nha_cung_cap" else name
            cur.execute(sql.SQL("SELECT * FROM {} ORDER BY {}").format(
                sql.Identifier(source), sql.Identifier(order_col)))
            return cur.fetchall()

    def save_catalog(self, name, data, key=None, *, actor=None, original=None):
        spec = CATALOGS[name]
        with transaction() as cur:
            if key is None:
                query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING {}").format(
                    sql.Identifier(name), sql.SQL(",").join(map(sql.Identifier, data)),
                    sql.SQL(",").join(sql.Placeholder() for _ in data), sql.Identifier(spec["key"]))
                return one(cur, query, tuple(data.values()))[spec["key"]]
            fields = {k: v for k, v in data.items() if k != spec["key"]}
            if name in {"khach_hang", "xe"}:
                existing = one(cur, sql.SQL("SELECT * FROM {} WHERE {}=%s FOR UPDATE").format(
                    sql.Identifier(name),sql.Identifier(spec["key"])), (key,))
                require(original is None or all(existing[k] == original.get(k) for k in fields),
                        "Hồ sơ đã được người khác cập nhật. Hãy tải lại trước khi lưu.")
                if name == "xe" and fields["ma_kh"] != existing["ma_kh"]:
                    cur.execute("""INSERT INTO lich_su_chu_xe(bien_so,chu_cu,chu_moi,ma_nv) VALUES (%s,%s,%s,%s)""",
                                (key,existing["ma_kh"],fields["ma_kh"],actor))
            query = sql.SQL("UPDATE {} SET {} WHERE {}=%s RETURNING {}").format(
                sql.Identifier(name), sql.SQL(",").join(sql.SQL("{}=%s").format(sql.Identifier(k)) for k in fields),
                sql.Identifier(spec["key"]), sql.Identifier(spec["key"]))
            return one(cur, query, (*fields.values(), key))[spec["key"]]

    def options(self, name):
        queries = {
            "khach_hang": "SELECT ma_kh AS id, concat_ws(' · ',ho_ten,so_dien_thoai) AS label FROM khach_hang ORDER BY ho_ten",
            "hang_xe": "SELECT ma_hang_xe AS id, ten_hang_xe AS label FROM hang_xe WHERE dang_hoat_dong ORDER BY ten_hang_xe",
            "xe": """SELECT xe.bien_so AS id,kh.ma_kh,
                xe.bien_so || ' · ' || kh.ho_ten || CASE WHEN xe.doi_xe IS NOT NULL AND btrim(xe.doi_xe)<>'' THEN ' (' || xe.doi_xe || ')' ELSE '' END AS label,
                kh.ho_ten, kh.so_dien_thoai, xe.doi_xe, COALESCE(debt.amount,0) AS cong_no
                FROM xe JOIN khach_hang kh USING(ma_kh)
                LEFT JOIN LATERAL (SELECT SUM(v.so_con_no) AS amount FROM phieu_tiep_nhan t
                    JOIN phieu_sua_chua p USING(ma_phieu_tn) JOIN v_cong_no_hoa_don v USING(ma_psc)
                    WHERE t.ma_kh_tiep_nhan=kh.ma_kh) debt ON TRUE ORDER BY xe.bien_so""",
            "dich_vu": "SELECT ma_dich_vu AS id, ten_dich_vu AS label, thoi_gian_dinh_muc_gio AS hours FROM dich_vu WHERE dang_hoat_dong ORDER BY ten_dich_vu",
            "phu_tung": "SELECT ma_phu_tung AS id, ten_phu_tung || ' · tồn ' || so_luong_ton AS label FROM phu_tung WHERE dang_hoat_dong ORDER BY ten_phu_tung",
            "nha_cung_cap": "SELECT ma_ncc AS id, ten_ncc AS label FROM nha_cung_cap WHERE dang_hoat_dong ORDER BY ten_ncc",
            "ktv": """SELECT nv.ma_nv AS id,
                nv.ho_ten || CASE WHEN busy.n=0 THEN ' (Rảnh)' ELSE ' (Đang làm ' || busy.n || ' việc)' END AS label,
                busy.n AS busy
                FROM nhan_vien nv JOIN tai_khoan tk USING(ma_nv)
                JOIN vai_tro vt USING(ma_vai_tro)
                CROSS JOIN LATERAL (SELECT COUNT(*) AS n FROM chi_tiet_dich_vu c
                    JOIN phieu_sua_chua p USING(ma_psc) WHERE c.ma_ktv_thuc_hien=nv.ma_nv
                    AND c.trang_thai_cong_viec='DANG_THUC_HIEN' AND c.ket_thuc_luc IS NULL
                    AND p.trang_thai_sua_chua IN ('DANG_SUA_CHUA','CHO_DUYET_BO_SUNG','CHO_PHU_TUNG')) busy
                WHERE ten_vai_tro='KY_THUAT_VIEN'
                AND trang_thai_lam_viec AND NOT trang_thai_khoa
                ORDER BY busy.n,nv.ho_ten""",
            "vai_tro": "SELECT ma_vai_tro AS id, ten_vai_tro AS label FROM vai_tro ORDER BY ma_vai_tro",
        }
        with transaction() as cur:
            cur.execute(queries[name])
            return cur.fetchall()

    @staticmethod
    def _validate_booking_slot(cur, appointment_date, appointment_time, technician, exclude=None):
        slot_key = f"garage-booking:{appointment_date.isoformat()}:{appointment_time.isoformat()}"
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (slot_key,))
        cur.execute("SELECT (%s::date + %s::time) >= LOCALTIMESTAMP AS valid", (appointment_date, appointment_time))
        require(cur.fetchone()["valid"], "Thời điểm hẹn phải từ hiện tại trở đi.")
        if technician is not None:
            cur.execute("""SELECT 1 FROM nhan_vien nv JOIN tai_khoan tk USING(ma_nv)
                JOIN vai_tro vt USING(ma_vai_tro) WHERE nv.ma_nv=%s AND nv.trang_thai_lam_viec
                AND NOT tk.trang_thai_khoa AND vt.ten_vai_tro='KY_THUAT_VIEN'""", (technician,))
            require(cur.fetchone() is not None, "Kỹ thuật viên phụ trách không còn khả dụng.")
            cur.execute("""SELECT 1 FROM lich_hen WHERE ma_ktv_phu_trach=%s AND ngay_hen=%s AND gio_hen=%s
                AND trang_thai IN (%s,%s) AND (%s IS NULL OR ma_lich_hen<>%s)""",
                (technician, appointment_date, appointment_time, LH.CHO_XAC_NHAN.value,
                 LH.DA_XAC_NHAN.value, exclude, exclude))
            require(cur.fetchone() is None, "Kỹ thuật viên đã có lịch trong khung giờ này.")
        cur.execute("""SELECT COUNT(*) AS total FROM lich_hen WHERE ngay_hen=%s AND gio_hen=%s
            AND trang_thai IN (%s,%s) AND (%s IS NULL OR ma_lich_hen<>%s)""",
            (appointment_date, appointment_time, LH.CHO_XAC_NHAN.value,
             LH.DA_XAC_NHAN.value, exclude, exclude))
        require(cur.fetchone()["total"] < BOOKING_SLOT_CAPACITY,
                f"Khung giờ này đã đủ {BOOKING_SLOT_CAPACITY} xe tiếp nhận.")

    @staticmethod
    def _resolve_booking_customer(cur, data):
        plate = data.get("bien_so")
        customer = data.get("ma_khach_hang")
        if plate:
            cur.execute("""SELECT x.bien_so,x.ma_kh,kh.ho_ten,kh.so_dien_thoai FROM xe x
                JOIN khach_hang kh USING(ma_kh) WHERE chuan_hoa_bien_so(x.bien_so)=chuan_hoa_bien_so(%s)""", (plate,))
            vehicle = cur.fetchone()
            if vehicle:
                require(customer is None or customer == vehicle["ma_kh"],
                        "Xe đã thuộc một khách hàng khác trong hệ thống.")
                data["bien_so"] = vehicle["bien_so"]
                data["ma_khach_hang"] = vehicle["ma_kh"]
        if data.get("ma_khach_hang") is not None:
            cur.execute("SELECT 1 FROM khach_hang WHERE ma_kh=%s", (data["ma_khach_hang"],))
            require(cur.fetchone() is not None, "Khách hàng không còn tồn tại.")

    def tao_lich_hen(self, data):
        with transaction() as cur:
            self._resolve_booking_customer(cur, data)
            self._validate_booking_slot(cur, data["ngay_hen"], data["gio_hen"], data.get("ma_ktv_phu_trach"))
            return one(cur, """INSERT INTO lich_hen
                (bien_so,ma_khach_hang,ten_khach,so_dien_thoai,ngay_hen,gio_hen,
                 noi_dung_yeu_cau,trang_thai,ma_ktv_phu_trach)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING ma_lich_hen""",
                (data.get("bien_so"), data.get("ma_khach_hang"), data["ten_khach"], data["so_dien_thoai"],
                 data["ngay_hen"], data["gio_hen"], data["noi_dung_yeu_cau"], data["trang_thai"],
                 data.get("ma_ktv_phu_trach")))["ma_lich_hen"]

    def cap_nhat_lich_hen(self, booking_id, data):
        with transaction() as cur:
            booking = one(cur, "SELECT * FROM lich_hen WHERE ma_lich_hen=%s FOR UPDATE", (booking_id,))
            require(booking["trang_thai"] not in (LH.DA_TIEP_NHAN.value, LH.DA_HUY.value),
                    "Lịch hẹn đã kết thúc và không thể chỉnh sửa.")
            self._resolve_booking_customer(cur, data)
            self._validate_booking_slot(cur, data["ngay_hen"], data["gio_hen"],
                                        data.get("ma_ktv_phu_trach"), booking_id)
            cur.execute("""UPDATE lich_hen SET bien_so=%s,ma_khach_hang=%s,ten_khach=%s,
                so_dien_thoai=%s,ngay_hen=%s,gio_hen=%s,noi_dung_yeu_cau=%s,trang_thai=%s,
                ma_ktv_phu_trach=%s,cap_nhat_luc=LOCALTIMESTAMP WHERE ma_lich_hen=%s""",
                (data.get("bien_so"), data.get("ma_khach_hang"), data["ten_khach"], data["so_dien_thoai"],
                 data["ngay_hen"], data["gio_hen"], data["noi_dung_yeu_cau"], data["trang_thai"],
                 data.get("ma_ktv_phu_trach"), booking_id))

    def huy_lich_hen(self, booking_id):
        with transaction() as cur:
            booking = one(cur, "SELECT * FROM lich_hen WHERE ma_lich_hen=%s FOR UPDATE", (booking_id,))
            require(booking["trang_thai"] != LH.DA_TIEP_NHAN.value, "Lịch hẹn đã được tiếp nhận.")
            require(booking["trang_thai"] != LH.DA_HUY.value, "Lịch hẹn đã được hủy.")
            cur.execute("UPDATE lich_hen SET trang_thai=%s,cap_nhat_luc=LOCALTIMESTAMP WHERE ma_lich_hen=%s",
                        (LH.DA_HUY.value, booking_id))

    def lay_danh_sach_lich_hen(self, appointment_date=None, status=None):
        with transaction() as cur:
            cur.execute("""SELECT l.*,nv.ho_ten AS ten_ktv,x.doi_xe,
                (x.bien_so IS NOT NULL) AS xe_da_dang_ky FROM lich_hen l
                LEFT JOIN nhan_vien nv ON nv.ma_nv=l.ma_ktv_phu_trach
                LEFT JOIN xe x ON chuan_hoa_bien_so(x.bien_so)=chuan_hoa_bien_so(l.bien_so)
                WHERE (%s::date IS NULL OR l.ngay_hen=%s) AND (%s::text IS NULL OR l.trang_thai=%s)
                ORDER BY l.ngay_hen,l.gio_hen,l.ma_lich_hen""",
                (appointment_date, appointment_date, status, status))
            return cur.fetchall()

    def lay_lich_hen(self, booking_id):
        with transaction() as cur:
            return one(cur, """SELECT l.*,nv.ho_ten AS ten_ktv,x.doi_xe,
                (x.bien_so IS NOT NULL) AS xe_da_dang_ky FROM lich_hen l
                LEFT JOIN nhan_vien nv ON nv.ma_nv=l.ma_ktv_phu_trach
                LEFT JOIN xe x ON chuan_hoa_bien_so(x.bien_so)=chuan_hoa_bien_so(l.bien_so)
                WHERE l.ma_lich_hen=%s""", (booking_id,))

    def orders(self):
        with transaction() as cur:
            cur.execute("""SELECT p.*, tn.bien_so, tn.so_odo, tn.tinh_trang_ban_dau,
                tn.ngay_tiep_nhan, kh.ma_kh, kh.ho_ten, kh.so_dien_thoai, hg.qua_hen,h.hen_hieu_luc,
                ready.ma_psc IS NOT NULL AS san_sang_giao FROM phieu_sua_chua p
                JOIN v_hen_giao hg USING(ma_psc) JOIN v_hen_giao_hieu_luc h USING(ma_psc)
                LEFT JOIN v_xe_san_sang_giao ready USING(ma_psc)
                JOIN phieu_tiep_nhan tn USING(ma_phieu_tn) JOIN xe x USING(bien_so)
                JOIN khach_hang kh ON kh.ma_kh=tn.ma_kh_tiep_nhan ORDER BY p.ma_psc DESC""")
            return cur.fetchall()

    @staticmethod
    def lock_order(cur, order_id):
        return one(cur, "SELECT * FROM phieu_sua_chua WHERE ma_psc=%s FOR UPDATE", (order_id,))

    @staticmethod
    def change_state(cur, p, state, actor, note=""):
        old = p["trang_thai_sua_chua"]
        if old == state.value:
            return
        cur.execute("UPDATE phieu_sua_chua SET trang_thai_sua_chua=%s WHERE ma_psc=%s", (state.value, p["ma_psc"]))
        cur.execute("""INSERT INTO lich_su_trang_thai_phieu
            (ma_psc,ma_nv,trang_thai_cu,trang_thai_moi,ghi_chu) VALUES (%s,%s,%s,%s,%s)""",
                    (p["ma_psc"], actor, old, state.value, note))
        p["trang_thai_sua_chua"] = state.value

    @staticmethod
    def close_intake(cur, p):
        cur.execute("UPDATE phieu_tiep_nhan SET trang_thai_tn=%s WHERE ma_phieu_tn=%s", (TN.DA_DONG.value, p["ma_phieu_tn"]))

    def last_odo(self, bien_so):
        """Trả về mốc ODO của xe, hoặc None nếu chưa có lịch sử."""
        with transaction() as cur:
            return self.recorded_odo(cur, bien_so)

    @staticmethod
    def recorded_odo(cur, plate):
        return one(cur, """SELECT MAX(GREATEST(tn.so_odo,g.odo_ra)) AS odo
            FROM phieu_tiep_nhan tn LEFT JOIN phieu_sua_chua p USING(ma_phieu_tn)
            LEFT JOIN giao_xe g USING(ma_psc) WHERE chuan_hoa_bien_so(tn.bien_so)=chuan_hoa_bien_so(%s)""", (plate,))["odo"]

    def change_plate(self, old, new, reason, actor):
        with transaction() as cur:
            vehicle = one(cur, "SELECT bien_so FROM xe WHERE bien_so=%s FOR UPDATE", (old,))
            require(vehicle["bien_so"] != new, "Biển số mới trùng biển đang lưu.")
            cur.execute("UPDATE xe SET bien_so=%s WHERE bien_so=%s", (new, old))
            cur.execute("""INSERT INTO lich_su_bien_so(bien_so_xe,bien_so_cu,bien_so_moi,ly_do,ma_nv)
                VALUES (%s,%s,%s,%s,%s)""", (new, old, new, reason, actor))

    def customer_contacts(self, customer):
        with transaction() as cur:
            cur.execute("SELECT * FROM lien_he_khach_hang WHERE ma_kh=%s ORDER BY ho_ten", (customer,))
            return cur.fetchall()

    def add_customer_contact(self, customer, name, phone, email):
        with transaction() as cur:
            cur.execute("INSERT INTO lien_he_khach_hang(ma_kh,ho_ten,so_dien_thoai,email) VALUES (%s,%s,%s,%s)",
                        (customer,name,phone,email))

    def merge_customer(self, source, target, reason, actor):
        with transaction() as cur:
            require(source != target, "Chọn hồ sơ khách khác làm hồ sơ giữ lại.")
            cur.execute("SELECT * FROM khach_hang WHERE ma_kh IN (%s,%s) ORDER BY ma_kh FOR UPDATE", (source,target))
            customers = {row["ma_kh"]:row for row in cur.fetchall()}
            require(len(customers) == 2, "Một trong hai hồ sơ đã thay đổi.")
            old = customers[source]
            cur.execute("INSERT INTO lien_he_khach_hang(ma_kh,ho_ten,so_dien_thoai,email) VALUES (%s,%s,%s,%s)",
                        (target,old["ho_ten"],old["so_dien_thoai"],old["email"]))
            cur.execute("UPDATE lien_he_khach_hang SET ma_kh=%s WHERE ma_kh=%s", (target,source))
            cur.execute("UPDATE xe SET ma_kh=%s WHERE ma_kh=%s", (target,source))
            cur.execute("UPDATE phieu_tiep_nhan SET ma_kh_tiep_nhan=%s WHERE ma_kh_tiep_nhan=%s", (target,source))
            cur.execute("UPDATE lich_su_chu_xe SET chu_cu=%s WHERE chu_cu=%s", (target,source))
            cur.execute("UPDATE lich_su_chu_xe SET chu_moi=%s WHERE chu_moi=%s", (target,source))
            cur.execute("DELETE FROM khach_hang WHERE ma_kh=%s", (source,))
            audit_data = json.dumps({"tu":dict(old),"giu_lai":target,"ly_do":reason}, ensure_ascii=False)
            self.audit(cur,actor,"Gộp hồ sơ khách",audit_data)

    def _create_intake(self, cur, plate, odo, condition, actor, fuel_level=None, exterior="", assets="",
                       due_date=None, images="", *, confirmed=False, inspection=None):
        vehicle = one(cur, "SELECT bien_so,ma_kh FROM xe WHERE chuan_hoa_bien_so(bien_so)=chuan_hoa_bien_so(%s) FOR UPDATE", (plate,))
        plate = vehicle["bien_so"]
        self.validate_delivery_time(cur, due_date, confirmed)
        recorded = self.recorded_odo(cur, plate)
        if recorded is not None:
            require(odo >= recorded, f"ODO không được nhỏ hơn mốc đã ghi của xe ({format_number(recorded)} km).")
        inspection = inspection or {}
        tn = one(cur, """INSERT INTO phieu_tiep_nhan (bien_so,ma_nv_tiep_nhan,so_odo,tinh_trang_ban_dau,
            muc_nhien_lieu,tinh_trang_ngoai_that,tai_san_de_lai,anh_tiep_nhan,ma_kh_tiep_nhan,
            nguoi_mang_xe,so_chia_khoa,giu_phu_tung_cu,hu_hong,chu_ky)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING ma_phieu_tn""",
            (plate, actor, odo, condition, fuel_level, exterior or '', assets or '', images or '', vehicle["ma_kh"],
             inspection.get("driver"),inspection.get("keys"),bool(inspection.get("keep_parts")),inspection.get("damage"),inspection.get("signature")))
        for name,mime,content in inspection.get("photos", ()):
            cur.execute("INSERT INTO anh_bien_ban_tiep_nhan(ma_phieu_tn,ten_tep,mime,noi_dung) VALUES (%s,%s,%s,%s)",
                        (tn["ma_phieu_tn"],name,mime,content))
        p = one(cur, "INSERT INTO phieu_sua_chua (ma_phieu_tn,hen_giao_luc,hen_giao_goc_luc) VALUES (%s,%s,%s) RETURNING ma_psc",
                (tn["ma_phieu_tn"], due_date,due_date))
        if inspection.get("oil_service"):
            cur.execute("""INSERT INTO chi_tiet_dich_vu(ma_psc,ma_dich_vu,so_luong,don_gia_cong_thoi_diem,thanh_tien,gio_dinh_muc)
                SELECT %s,ma_dich_vu,1,don_gia_cong_hien_tai,don_gia_cong_hien_tai,thoi_gian_dinh_muc_gio
                FROM dich_vu WHERE dang_hoat_dong AND lower(ten_dich_vu)='thay dầu động cơ'
                ORDER BY ma_dich_vu LIMIT 1""", (p["ma_psc"],))
        cur.execute("""INSERT INTO lich_su_trang_thai_phieu (ma_psc,ma_nv,trang_thai_moi,ghi_chu)
            VALUES (%s,%s,%s,%s)""", (p["ma_psc"], actor, P.CHO_BAO_GIA.value, condition))
        return p["ma_psc"]

    def receive(self, plate, odo, condition, actor, fuel_level=None, exterior="", assets="", due_date=None, images="", *, confirmed=False, inspection=None):
        with transaction() as cur:
            return self._create_intake(cur, plate, odo, condition, actor, fuel_level, exterior, assets,
                                       due_date, images, confirmed=confirmed, inspection=inspection)

    def tiep_nhan_tu_lich_hen(self, booking_id, odo, condition, actor, fuel_level=None, exterior="", assets="",
                              due_date=None, images="", *, confirmed=False, inspection=None):
        with transaction() as cur:
            booking = one(cur, "SELECT * FROM lich_hen WHERE ma_lich_hen=%s FOR UPDATE", (booking_id,))
            require(booking["trang_thai"] == LH.DA_XAC_NHAN.value,
                    "Chỉ tiếp nhận lịch hẹn đã xác nhận.")
            require(booking["bien_so"], "Lịch hẹn chưa có biển số xe.")
            order_id = self._create_intake(cur, booking["bien_so"], odo, condition, actor, fuel_level,
                                           exterior, assets, due_date, images, confirmed=confirmed,
                                           inspection=inspection)
            cur.execute("""UPDATE lich_hen SET trang_thai=%s,ma_psc=%s,cap_nhat_luc=LOCALTIMESTAMP
                WHERE ma_lich_hen=%s""", (LH.DA_TIEP_NHAN.value, order_id, booking_id))
            return order_id

    def detail(self, order_id):
        with transaction() as cur:
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            p = one(cur, """SELECT p.*,tn.*,kh.ho_ten,kh.so_dien_thoai,x.doi_xe,hg.qua_hen,h.hen_hieu_luc FROM phieu_sua_chua p
                JOIN v_hen_giao hg USING(ma_psc) JOIN v_hen_giao_hieu_luc h USING(ma_psc)
                JOIN phieu_tiep_nhan tn USING(ma_phieu_tn) JOIN xe x USING(bien_so)
                JOIN khach_hang kh ON kh.ma_kh=tn.ma_kh_tiep_nhan WHERE p.ma_psc=%s""", (order_id,))
            cur.execute("""SELECT c.*,d.ten_dich_vu,n.ho_ten AS ktv,g.gio_thuc_te
                FROM chi_tiet_dich_vu c
                JOIN dich_vu d USING(ma_dich_vu) LEFT JOIN nhan_vien n ON n.ma_nv=c.ma_ktv_thuc_hien
                LEFT JOIN v_gio_sua_chua g USING(ma_ctdv)
                WHERE ma_psc=%s ORDER BY ma_ctdv""", (order_id,))
            services = cur.fetchall()
            cur.execute("""SELECT c.*,pt.ten_phu_tung,pt.so_luong_ton,
                COALESCE((SELECT SUM(v.so_luong_thuc_dung) FROM v_phu_tung_thuc_dung v
                WHERE v.ma_psc=c.ma_psc AND v.ma_phu_tung=c.ma_phu_tung),0) AS da_xuat
                FROM chi_tiet_bao_gia_phu_tung c JOIN phu_tung pt USING(ma_phu_tung)
                WHERE ma_psc=%s ORDER BY ma_ctbg""", (order_id,))
            parts = cur.fetchall()
            cur.execute("""SELECT c.*,pt.ten_phu_tung,v.so_luong_da_tra,v.so_luong_thuc_dung,
                v.thanh_tien_thuc FROM chi_tiet_phu_tung_su_dung c JOIN phu_tung pt USING(ma_phu_tung)
                JOIN v_phu_tung_thuc_dung v USING(ma_ctpt) WHERE c.ma_psc=%s ORDER BY ma_ctpt""", (order_id,))
            used = cur.fetchall()
            cur.execute("""SELECT ls.*,nv.ho_ten FROM lich_su_trang_thai_phieu ls
                JOIN nhan_vien nv USING(ma_nv) WHERE ma_psc=%s ORDER BY ma_ls DESC""", (order_id,))
            history = cur.fetchall()
            cur.execute("""SELECT ma_hoa_don,tong_thanh_toan,tien_giam_gia,thue_vat,tong_da_thu,so_con_no
                FROM hoa_don JOIN v_cong_no_hoa_don USING(ma_hoa_don,ma_psc,tong_thanh_toan)
                WHERE ma_psc=%s""", (order_id,))
            invoice = cur.fetchone()
            cur.execute("SELECT * FROM hoa_don WHERE ma_psc=%s AND la_ban_nhap", (order_id,))
            draft = cur.fetchone()
            records = {}
            for key, query in (
                ("handover", """SELECT g.ma_psc,g.nguoi_nhan,g.giao_luc,g.odo_ra,g.bao_duong_tiep_odo,g.bao_duong_tiep_ngay,
                    g.chu_ky_nguoi_nhan IS NOT NULL AS co_chu_ky,nv.ho_ten AS nhan_vien FROM giao_xe g
                    JOIN nhan_vien nv ON nv.ma_nv=g.ma_nv_giao WHERE ma_psc=%s"""),
                ("debt_approval", """SELECT d.*,nv.ho_ten AS nhan_vien FROM duyet_giao_no d
                    JOIN nhan_vien nv ON nv.ma_nv=d.ma_nv_duyet WHERE ma_psc=%s"""),
                ("inspection", """SELECT n.*,nv.ho_ten AS nhan_vien FROM nghiem_thu n
                    JOIN nhan_vien nv USING(ma_nv) WHERE ma_psc=%s"""),
                ("stop", """SELECT d.*,nv.ho_ten AS nhan_vien FROM dung_sua_chua d
                    JOIN nhan_vien nv USING(ma_nv) WHERE ma_psc=%s"""),
            ):
                cur.execute(query, (order_id,))
                records[key] = cur.fetchone()
            cur.execute("SELECT ma_ctdv,tien_tinh FROM v_tien_cong_tinh WHERE ma_psc=%s", (order_id,))
            labor = {r["ma_ctdv"]: r["tien_tinh"] for r in cur.fetchall()}
            cur.execute("""SELECT d.*,nv.ho_ten AS nguoi_duyet FROM duyet_giam_gia d
                LEFT JOIN nhan_vien nv ON nv.ma_nv=d.ma_nv_duyet
                WHERE ma_psc=%s AND trang_thai<>'THAY_THE'""", (order_id,))
            records["discount_approval"] = cur.fetchone()
            records["waiting"] = waiting_info(cur, order_id)
            cur.execute("""SELECT b.ma_bang_chung,b.ten_tep,b.dinh_dang,b.tao_luc,n.ho_ten,
                octet_length(b.noi_dung) AS dung_luong FROM bang_chung_sua_chua b
                JOIN nhan_vien n USING(ma_nv) WHERE b.ma_psc=%s ORDER BY b.ma_bang_chung""", (order_id,))
            records["evidence"] = cur.fetchall()
            return {"order": p, "services": services, "parts": parts, "used": used,
                    "history": history, "labor": labor, **records,
                    "invoice": invoice, "invoice_id": invoice["ma_hoa_don"] if invoice else None, "invoice_draft": draft}

    def diagnosis(self, order_id, text):
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            require(p["trang_thai_sua_chua"] in (P.CHO_BAO_GIA, P.CHO_DUYET_BAO_GIA), "Chẩn đoán chỉ sửa được trước khi duyệt báo giá.")
            cur.execute("UPDATE phieu_sua_chua SET chan_doan_ky_thuat=%s WHERE ma_psc=%s", (text, order_id))

    def add_quote(self, order_id, kind, item_id, qty, actor, merge=False, additional=False):
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            state = p["trang_thai_sua_chua"]
            require(state in (P.CHO_BAO_GIA, P.DA_DUYET_BAO_GIA, P.DANG_SUA_CHUA,
                              P.CHO_PHU_TUNG, P.CHO_DUYET_BO_SUNG), "Không thể thêm hạng mục ở trạng thái hiện tại.")
            supplement = state != P.CHO_BAO_GIA
            require(supplement == additional, "Hãy dùng đúng luồng báo giá ban đầu hoặc báo giá bổ sung.")
            target_type = "BO_SUNG" if supplement else "BAO_GIA"
            if kind == "service":
                cur.execute("""SELECT ma_ctdv,so_luong,da_duyet,loai_hang_muc,don_gia_cong_thoi_diem FROM chi_tiet_dich_vu
                    WHERE ma_psc=%s AND ma_dich_vu=%s ORDER BY ma_ctdv""", (order_id, item_id))
                lines = cur.fetchall()
                if lines:
                    existing = lines[0]
                    price = format_number(existing["don_gia_cong_thoi_diem"])
                    require(merge, f"Dịch vụ này đã có trong phiếu (đơn giá {price} đ).")
                    require(len(lines)==1 and not existing["da_duyet"] and existing["loai_hang_muc"]==target_type,
                            "Dòng đã duyệt hoặc có nhiều dòng lịch sử. Giữ nguyên số lượng đã ghi.")
                    new_qty = existing["so_luong"] + qty
                    require(new_qty <= 9999, "Tổng số lượng dịch vụ tối đa là 9.999.")
                    cur.execute("""UPDATE chi_tiet_dich_vu SET so_luong=%s, thanh_tien=%s WHERE ma_ctdv=%s""",
                                (new_qty, new_qty * existing["don_gia_cong_thoi_diem"], existing["ma_ctdv"]))
                else:
                    require(not merge, "Dòng dịch vụ đã thay đổi. Hãy tải lại phiếu.")
                    item = one(cur, "SELECT * FROM dich_vu WHERE ma_dich_vu=%s AND dang_hoat_dong FOR SHARE", (item_id,))
                    price = item["don_gia_cong_hien_tai"]
                    cur.execute("""INSERT INTO chi_tiet_dich_vu (ma_psc,ma_dich_vu,loai_hang_muc,so_luong,
                        don_gia_cong_thoi_diem,thanh_tien,gio_dinh_muc) VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                                (order_id, item_id, target_type, qty, price, qty * price, item["thoi_gian_dinh_muc_gio"]))
            else:
                item = one(cur, "SELECT * FROM phu_tung WHERE ma_phu_tung=%s AND dang_hoat_dong FOR SHARE", (item_id,))
                price = item["don_gia_ban_hien_tai"]
                cur.execute("""SELECT ma_ctbg,so_luong_du_kien,don_gia_ban_du_kien
                    FROM chi_tiet_bao_gia_phu_tung WHERE ma_psc=%s AND ma_phu_tung=%s AND loai_hang_muc=%s
                    AND NOT da_duyet ORDER BY ma_ctbg LIMIT 1""",
                    (order_id, item_id, target_type))
                existing = cur.fetchone()
                require(not merge or existing, "Dòng phụ tùng đã thay đổi. Hãy tải lại phiếu.")
                if existing and merge:
                    new_qty = existing["so_luong_du_kien"] + qty
                    require(new_qty <= 9999, "Tổng số lượng phụ tùng tối đa là 9.999.")
                    cur.execute("""UPDATE chi_tiet_bao_gia_phu_tung SET so_luong_du_kien=%s, thanh_tien_du_kien=%s WHERE ma_ctbg=%s""",
                                (new_qty, new_qty * existing["don_gia_ban_du_kien"], existing["ma_ctbg"]))
                else:
                    cur.execute("""INSERT INTO chi_tiet_bao_gia_phu_tung (ma_psc,ma_phu_tung,loai_hang_muc,
                        so_luong_du_kien,don_gia_ban_du_kien,thanh_tien_du_kien) VALUES (%s,%s,%s,%s,%s,%s)""",
                                (order_id, item_id, target_type, qty, price, qty * price))
            if supplement:
                self.change_state(cur, p, P.CHO_DUYET_BO_SUNG, actor, "Thêm hạng mục bổ sung chờ khách duyệt")

    def remove_quote(self, order_id, kind, line_id):
        table, key = (("chi_tiet_dich_vu", "ma_ctdv") if kind == "service" else ("chi_tiet_bao_gia_phu_tung", "ma_ctbg"))
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            require(p["trang_thai_sua_chua"] in (P.CHO_BAO_GIA, P.CHO_DUYET_BO_SUNG), "Báo giá đã gửi hoặc đã duyệt, không thể xóa.")
            query = sql.SQL("DELETE FROM {} WHERE {}=%s AND ma_psc=%s AND NOT da_duyet RETURNING {}").format(
                sql.Identifier(table), sql.Identifier(key), sql.Identifier(key))
            one(cur, query, (line_id, order_id))

    def quote_action(self, order_id, action, actor, note=""):
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            state = p["trang_thai_sua_chua"]
            if action in ("send", "approve"):
                cur.execute("""SELECT 1 FROM chi_tiet_dich_vu WHERE ma_psc=%s
                    GROUP BY ma_dich_vu HAVING COUNT(*)>1 AND BOOL_OR(NOT da_duyet)""", (order_id,))
                require(cur.fetchone() is None,
                        "Báo giá có dịch vụ trùng từ phiên bản cũ. Hãy chỉnh báo giá và bỏ dòng trùng trước khi gửi hoặc duyệt.")
            if action == "send":
                require(state == P.CHO_BAO_GIA, "Phiếu không ở bước lập báo giá.")
                require(bool(p["chan_doan_ky_thuat"]), "Vui lòng ghi chẩn đoán kỹ thuật trước khi gửi báo giá.")
                counts = one(cur, """SELECT (SELECT COUNT(*) FROM chi_tiet_dich_vu WHERE ma_psc=%s) +
                    (SELECT COUNT(*) FROM chi_tiet_bao_gia_phu_tung WHERE ma_psc=%s) AS n""", (order_id, order_id))
                require(counts["n"] > 0, "Cần ít nhất một dịch vụ hoặc phụ tùng trong báo giá.")
                self.change_state(cur, p, P.CHO_DUYET_BAO_GIA, actor, "Gửi báo giá cho khách")
            elif action == "edit":
                require(state == P.CHO_DUYET_BAO_GIA, "Phiếu không ở bước chờ duyệt báo giá.")
                self.change_state(cur, p, P.CHO_BAO_GIA, actor, "Khách yêu cầu chỉnh sửa báo giá")
            elif action == "approve":
                require(state in (P.CHO_DUYET_BAO_GIA, P.CHO_DUYET_BO_SUNG), "Không có báo giá chờ duyệt.")
                cur.execute("UPDATE chi_tiet_dich_vu SET da_duyet=TRUE WHERE ma_psc=%s", (order_id,))
                cur.execute("UPDATE chi_tiet_bao_gia_phu_tung SET da_duyet=TRUE WHERE ma_psc=%s", (order_id,))
                self.change_state(cur, p, self.resume_state(cur, order_id), actor, "Khách đồng ý báo giá" + (": " + note if note else ""))
            elif action == "reject_supplement":
                require(state == P.CHO_DUYET_BO_SUNG, "Không có báo giá bổ sung chờ duyệt.")
                cur.execute("DELETE FROM chi_tiet_dich_vu WHERE ma_psc=%s AND NOT da_duyet", (order_id,))
                cur.execute("DELETE FROM chi_tiet_bao_gia_phu_tung WHERE ma_psc=%s AND NOT da_duyet", (order_id,))
                self.change_state(cur, p, self.resume_state(cur, order_id), actor, "Khách từ chối bổ sung: " + note)
            elif action == "cancel":
                require(state in (P.CHO_BAO_GIA, P.CHO_DUYET_BAO_GIA), "Chỉ hủy phiếu trước khi khách duyệt sửa chữa.")
                require(bool(note.strip()), "Vui lòng nhập lý do hủy.")
                cur.execute("UPDATE phieu_sua_chua SET ly_do_huy=%s WHERE ma_psc=%s", (note, order_id))
                self.change_state(cur, p, P.DA_HUY, actor, note)
                self.close_intake(cur, p)
            elif action == "customer_reject":
                require(state in (P.CHO_BAO_GIA, P.CHO_DUYET_BAO_GIA), "Chỉ từ chối khi đang chờ báo giá hoặc duyệt báo giá.")
                require(bool(note.strip()), "Vui lòng nhập lý do khách từ chối.")
                cur.execute("UPDATE phieu_sua_chua SET ly_do_tu_choi=%s WHERE ma_psc=%s", (note, order_id))
                self.change_state(cur, p, P.KHACH_TU_CHOI, actor, "Khách từ chối báo giá: " + note)
                self.close_intake(cur, p)

    @staticmethod
    def resume_state(cur, order_id):
        cur.execute("SELECT 1 FROM yeu_cau_nhap_sua_chua WHERE ma_psc=%s AND ket_thuc_luc IS NULL", (order_id,))
        if cur.fetchone():
            return P.CHO_PHU_TUNG
        n = one(cur, "SELECT COUNT(*) AS n FROM chi_tiet_dich_vu WHERE ma_psc=%s AND trang_thai_cong_viec<>%s",
                (order_id, CV.CHO_THUC_HIEN.value))["n"]
        return P.DANG_SUA_CHUA if n else P.DA_DUYET_BAO_GIA

    def task_action(self, order_id, line_id, action, actor, technician=None, is_owner=False):
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            require(p["trang_thai_sua_chua"] in (P.DA_DUYET_BAO_GIA, P.DANG_SUA_CHUA, P.CHO_PHU_TUNG), "Phiếu phải được duyệt và không chờ duyệt bổ sung.")
            line = one(cur, "SELECT * FROM chi_tiet_dich_vu WHERE ma_psc=%s AND ma_ctdv=%s FOR UPDATE", (order_id, line_id))
            require(line["da_duyet"], "Dịch vụ chưa được khách duyệt.")
            if action == "assign":
                require(line["trang_thai_cong_viec"] == CV.CHO_THUC_HIEN, "Không đổi người thực hiện khi đã bắt đầu công việc.")
                one(cur, """SELECT n.ma_nv FROM nhan_vien n JOIN tai_khoan t USING(ma_nv)
                    JOIN vai_tro v USING(ma_vai_tro) WHERE n.ma_nv=%s AND trang_thai_lam_viec
                    AND NOT trang_thai_khoa AND ten_vai_tro='KY_THUAT_VIEN'""", (technician,))
                cur.execute("UPDATE chi_tiet_dich_vu SET ma_ktv_thuc_hien=%s WHERE ma_ctdv=%s", (technician, line_id))
            else:
                require(line["ma_ktv_thuc_hien"] is not None, "Cần phân công kỹ thuật viên trước.")
                require(is_owner or line["ma_ktv_thuc_hien"] == actor, "Bạn chỉ được cập nhật công việc được phân công cho mình.")
                expected, target = ((CV.CHO_THUC_HIEN, CV.DANG_THUC_HIEN) if action == "start" else (CV.DANG_THUC_HIEN, CV.HOAN_THANH))
                require(line["trang_thai_cong_viec"] == expected, "Thao tác không phù hợp với trạng thái công việc.")
                require(p["trang_thai_sua_chua"] != P.CHO_PHU_TUNG, "Cần tiếp tục sửa chữa sau khi bổ sung phụ tùng.")
                timestamp = sql.Identifier("bat_dau_luc" if action == "start" else "ket_thuc_luc")
                cur.execute(sql.SQL("UPDATE chi_tiet_dich_vu SET trang_thai_cong_viec=%s,{}=clock_timestamp()::timestamp WHERE ma_ctdv=%s")
                            .format(timestamp), (target.value, line_id))
                self.change_state(cur, p, P.DANG_SUA_CHUA, actor, "Cập nhật tiến độ dịch vụ")

    def repair_action(self, order_id, action, actor, checks=None, note="", evidence=()):
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            state = p["trang_thai_sua_chua"]
            if action == "wait":
                raise LoiNghiepVu("Hãy chọn phụ tùng thiếu và nhập giờ dự kiến hàng về.")
            elif action == "resume":
                require(state == P.CHO_PHU_TUNG, "Phiếu không chờ phụ tùng.")
                request = waiting_info(cur, order_id)
                if request and not request["ket_thuc_luc"]:
                    for row in sorted(request["parts"], key=lambda r: r["ma_phu_tung"]):
                        stock = one(cur, "SELECT so_luong_ton FROM phu_tung WHERE ma_phu_tung=%s FOR SHARE",
                                    (row["ma_phu_tung"],))
                        require(row["con_can"] <= stock["so_luong_ton"],
                                "Tồn kho chưa đủ cho yêu cầu phụ tùng của phiếu.")
                finish_wait(cur, order_id)
                self.change_state(cur, p, self.resume_state(cur, order_id), actor, "Tiếp tục sửa chữa")
            else:
                require(state in (P.DA_DUYET_BAO_GIA, P.DANG_SUA_CHUA), "Phiếu chưa sẵn sàng nghiệm thu.")
                unfinished = one(cur, "SELECT COUNT(*) AS n FROM chi_tiet_dich_vu WHERE ma_psc=%s AND (NOT da_duyet OR trang_thai_cong_viec<>%s)", (order_id, CV.HOAN_THANH.value))
                require(unfinished["n"] == 0, "Cần hoàn thành tất cả dịch vụ trước khi nghiệm thu.")
                missing = one(cur, """SELECT COUNT(*) AS n FROM (SELECT ma_phu_tung,SUM(so_luong_du_kien) AS q
                    FROM chi_tiet_bao_gia_phu_tung WHERE ma_psc=%s AND da_duyet GROUP BY ma_phu_tung) b
                    WHERE b.q>COALESCE((SELECT SUM(so_luong_xuat) FROM chi_tiet_phu_tung_su_dung x
                    WHERE x.ma_psc=%s AND x.ma_phu_tung=b.ma_phu_tung),0)""", (order_id, order_id))
                require(missing["n"] == 0, "Cần xuất đủ phụ tùng theo báo giá trước khi nghiệm thu.")
                cur.execute("""SELECT d.ten_dich_vu,c.da_duyet FROM chi_tiet_dich_vu c
                    JOIN dich_vu d USING(ma_dich_vu) WHERE c.ma_psc=%s""", (order_id,))
                extra_checks = needs_maintenance_checks(cur.fetchall())
                required_checks = CHECKLIST + (MAINTENANCE_CHECKS if extra_checks else [])
                require(checks and all(checks.get(key) is True for key, _ in required_checks),
                        "Cần xác nhận đủ các mục kiểm tra nghiệm thu.")
                cur.execute("""SELECT 1 FROM chi_tiet_dich_vu WHERE ma_psc=%s
                    AND da_duyet AND ma_ktv_thuc_hien=%s AND trang_thai_cong_viec=%s""",
                    (order_id, actor, CV.HOAN_THANH.value))
                require(cur.fetchone() is None, "Cần chủ garage hoặc kỹ thuật viên khác nghiệm thu chéo.")
                cur.execute("""INSERT INTO nghiem_thu (ma_psc,ma_nv,kiem_tra_cong_viec,kiem_tra_vat_tu,
                    kiem_tra_an_toan,kiem_tra_van_hanh,da_chay_thu,da_ve_sinh,da_tra_phu_tung_cu,da_rua_xe,
                    ghi_chu,reset_nhac_bao_duong,kiem_tra_nuoc_mat_dau_phanh)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (order_id, actor, *(checks[key] for key, _ in CHECKLIST),
                     *(checks.get(key) is True for key, _ in OPTIONAL_CHECKLIST), note,
                     True if extra_checks else None, True if extra_checks else None))
                for name, mime, content in evidence:
                    cur.execute("""INSERT INTO bang_chung_sua_chua (ma_psc,ten_tep,dinh_dang,noi_dung,ma_nv)
                        VALUES (%s,%s,%s,%s,%s)""", (order_id, name, mime, content, actor))
                cur.execute("UPDATE phieu_sua_chua SET ngay_hoan_thanh_thuc_te=CURRENT_TIMESTAMP WHERE ma_psc=%s", (order_id,))
                self.change_state(cur, p, P.HOAN_THANH_KY_THUAT, actor, "Nghiệm thu kỹ thuật đạt yêu cầu")
                self.save_invoice_draft(cur, order_id, actor)

    def wait_for_parts(self, order_id, parts, eta, actor):
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            require(p["trang_thai_sua_chua"] in (P.DA_DUYET_BAO_GIA, P.DANG_SUA_CHUA),
                    "Chỉ chuyển chờ phụ tùng sau khi báo giá đã duyệt.")
            now = one(cur, "SELECT clock_timestamp()::timestamp AS now")["now"]
            require(eta > now, "Giờ dự kiến hàng về phải ở tương lai.")
            request = one(cur, """INSERT INTO yeu_cau_nhap_sua_chua (ma_psc,ma_nv,hang_ve_du_kien)
                VALUES (%s,%s,%s) RETURNING ma_yeu_cau""", (order_id, actor, eta))
            for part in sorted(parts):
                stock = one(cur, "SELECT so_luong_ton FROM phu_tung WHERE ma_phu_tung=%s FOR SHARE", (part,))
                quantities = one(cur, """SELECT
                    (SELECT COALESCE(SUM(so_luong_du_kien),0) FROM chi_tiet_bao_gia_phu_tung
                        WHERE ma_psc=%s AND ma_phu_tung=%s AND da_duyet) AS approved,
                    (SELECT COALESCE(SUM(so_luong_thuc_dung),0) FROM v_phu_tung_thuc_dung
                        WHERE ma_psc=%s AND ma_phu_tung=%s) AS issued""", (order_id, part, order_id, part))
                needed = quantities["approved"] - quantities["issued"]
                require(needed > stock["so_luong_ton"], "Phụ tùng đã đủ hoặc không thuộc báo giá đã duyệt.")
                cur.execute("""INSERT INTO chi_tiet_yeu_cau_nhap (ma_yeu_cau,ma_phu_tung,so_luong,da_xuat_khi_cho)
                    VALUES (%s,%s,%s,%s)""", (request["ma_yeu_cau"], part, needed, quantities["issued"]))
            self.change_state(cur, p, P.CHO_PHU_TUNG, actor, f"Chờ vật tư · Yêu cầu nhập #{request['ma_yeu_cau']}")

    def pending_parts(self):
        with transaction() as cur:
            cur.execute("""SELECT q.ma_yeu_cau,q.ma_psc,t.bien_so,q.hang_ve_du_kien,
                f.ten_phu_tung,f.con_can,f.so_luong_ton,f.con_can<=f.so_luong_ton AS du_hang,
                EXISTS (SELECT 1 FROM v_phu_tung_can_cho other WHERE other.ma_yeu_cau=q.ma_yeu_cau
                    AND other.con_can>other.so_luong_ton) AS con_thieu,
                ARRAY_TO_STRING(ARRAY(SELECT ma_phieu_nhap FROM yeu_cau_nhap_phieu_nhap l
                    WHERE l.ma_yeu_cau=q.ma_yeu_cau ORDER BY ma_phieu_nhap), ', ') AS phieu_nhap
                FROM yeu_cau_nhap_sua_chua q JOIN v_phu_tung_can_cho f USING(ma_yeu_cau,ma_psc)
                JOIN phieu_sua_chua p USING(ma_psc) JOIN phieu_tiep_nhan t USING(ma_phieu_tn)
                WHERE q.ket_thuc_luc IS NULL ORDER BY q.hang_ve_du_kien,q.ma_yeu_cau,f.ten_phu_tung""")
            return cur.fetchall()

    def parts_requests(self):
        with transaction() as cur:
            cur.execute("""SELECT q.*,t.bien_so,f.ma_phu_tung,f.ten_phu_tung,f.con_can,f.so_luong_ton,c.ten_ncc,
                GREATEST(f.con_can-f.so_luong_ton,0) AS can_nhap,
                (SELECT string_agg(n.ma_phieu_nhap::text, ', ' ORDER BY n.ma_phieu_nhap)
                 FROM yeu_cau_nhap_phieu_nhap link JOIN phieu_nhap_kho n USING(ma_phieu_nhap)
                 WHERE link.ma_yeu_cau=q.ma_yeu_cau AND n.huy_luc IS NULL) AS phieu_nhap,
                h.hen_hieu_luc,q.hang_ve_du_kien>h.hen_hieu_luc AS ve_tre,
                CASE WHEN q.ly_do_huy IS NOT NULL THEN 'Đã hủy'
                     WHEN f.con_can=0 THEN 'Đã xuất'
                     WHEN q.ket_thuc_luc IS NOT NULL OR f.con_can<=f.so_luong_ton THEN 'Hàng đã về'
                     WHEN c.ma_ncc IS NOT NULL THEN 'Đã đặt' ELSE 'Chờ đặt' END AS stock_status
                FROM yeu_cau_nhap_sua_chua q JOIN v_phu_tung_can_cho f USING(ma_yeu_cau,ma_psc)
                JOIN phieu_sua_chua p USING(ma_psc) JOIN phieu_tiep_nhan t USING(ma_phieu_tn)
                JOIN v_hen_giao_hieu_luc h USING(ma_psc) LEFT JOIN nha_cung_cap c ON c.ma_ncc=q.ma_ncc_du_kien
                ORDER BY q.ket_thuc_luc IS NOT NULL,q.ma_yeu_cau DESC,f.ten_phu_tung""")
            return cur.fetchall()

    def update_parts_request(self, request, action, actor, supplier, reason):
        with transaction() as cur:
            order_id = one(cur, "SELECT ma_psc FROM yeu_cau_nhap_sua_chua WHERE ma_yeu_cau=%s", (request,))["ma_psc"]
            order = self.lock_order(cur, order_id)
            row = one(cur, "SELECT * FROM yeu_cau_nhap_sua_chua WHERE ma_yeu_cau=%s FOR UPDATE", (request,))
            require(row["ket_thuc_luc"] is None, "Yêu cầu này đã kết thúc.")
            if action == "order":
                one(cur, "SELECT ma_ncc FROM nha_cung_cap WHERE ma_ncc=%s AND dang_hoat_dong", (supplier,))
                cur.execute("UPDATE yeu_cau_nhap_sua_chua SET ma_ncc_du_kien=%s WHERE ma_yeu_cau=%s", (supplier, request))
            elif action == "ready":
                cur.execute("SELECT ma_phu_tung FROM chi_tiet_yeu_cau_nhap WHERE ma_yeu_cau=%s ORDER BY ma_phu_tung", (request,))
                for part in cur.fetchall():
                    one(cur, "SELECT 1 FROM phu_tung WHERE ma_phu_tung=%s FOR SHARE", (part["ma_phu_tung"],))
                cur.execute("SELECT 1 FROM v_phu_tung_can_cho WHERE ma_yeu_cau=%s AND con_can>so_luong_ton", (request,))
                require(cur.fetchone() is None, "Tồn kho chưa đủ. Hãy ghi nhận phiếu nhập trước.")
                cur.execute("UPDATE yeu_cau_nhap_sua_chua SET xac_nhan_hang_luc=LOCALTIMESTAMP,ma_nv_xac_nhan=%s WHERE ma_yeu_cau=%s", (actor,request))
            elif action == "cancel":
                finish_wait(cur, order_id, reason)
                if order["trang_thai_sua_chua"] == P.CHO_PHU_TUNG:
                    self.change_state(cur, order, self.resume_state(cur, order_id), actor,
                                      "Hủy yêu cầu phụ tùng · " + reason)

    def stop_order(self, order_id, note, charges, returns, actor):
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            require(p["trang_thai_sua_chua"] in (P.DANG_SUA_CHUA, P.CHO_PHU_TUNG, P.CHO_DUYET_BO_SUNG),
                    "Chỉ dừng phiếu đã bắt đầu sửa chữa.")
            cur.execute("""SELECT ma_ctdv,thanh_tien FROM chi_tiet_dich_vu
                WHERE ma_psc=%s AND da_duyet AND trang_thai_cong_viec<>%s""",
                (order_id, CV.CHO_THUC_HIEN.value))
            started = {r["ma_ctdv"]: r["thanh_tien"] for r in cur.fetchall()}
            require(started or p["trang_thai_sua_chua"] == P.DANG_SUA_CHUA,
                    "Phiếu chưa có công việc đã bắt đầu.")
            require(set(charges) == set(started), "Danh sách công đã thay đổi. Tải lại phiếu và chốt từng dòng.")
            require(all(charges[k] <= started[k] for k in charges), "Tiền công chốt không được vượt dòng đã duyệt.")
            cur.execute("""SELECT x.ma_ctpt,x.ma_phu_tung,x.so_luong_xuat,v.so_luong_da_tra
                FROM chi_tiet_phu_tung_su_dung x JOIN v_phu_tung_thuc_dung v USING(ma_ctpt)
                WHERE x.ma_psc=%s ORDER BY x.ma_phu_tung,x.ma_ctpt""", (order_id,))
            issued = cur.fetchall()
            require(set(returns) == {r["ma_ctpt"] for r in issued},
                    "Danh sách xuất đã thay đổi. Tải lại phiếu để đối chiếu.")
            cur.execute("INSERT INTO dung_sua_chua (ma_psc,ma_nv,ly_do) VALUES (%s,%s,%s)", (order_id, actor, note))
            for line, amount in charges.items():
                cur.execute("INSERT INTO dung_sua_tien_cong VALUES (%s,%s,%s)", (order_id, line, amount))
            for row in issued:
                line = row["ma_ctpt"]
                qty = returns[line]
                if qty:
                    self.record_return(cur, order_id, line, qty, "Dừng sửa: vật tư chưa dùng, còn đủ điều kiện", actor)
                used = row["so_luong_xuat"] - row["so_luong_da_tra"] - qty
                cur.execute("INSERT INTO dung_sua_vat_tu VALUES (%s,%s,%s,%s,%s,%s)",
                    (order_id, line, row["so_luong_xuat"], row["so_luong_da_tra"], qty, used))
            cur.execute("""UPDATE chi_tiet_dich_vu SET ket_thuc_luc=clock_timestamp()::timestamp
                WHERE ma_psc=%s AND bat_dau_luc IS NOT NULL AND ket_thuc_luc IS NULL""", (order_id,))
            finish_wait(cur, order_id, "Dừng sửa: " + note)
            self.change_state(cur, p, P.DUNG_SUA_CHUA, actor, "Dừng sửa, đã chốt công và vật tư: " + note)
            self.save_invoice_draft(cur, order_id, actor)

    @staticmethod
    def record_stock(cur, part, kind, reference, before, after, actor):
        return one(cur, """INSERT INTO bien_dong_kho (ma_phu_tung,loai,ma_tham_chieu,ton_truoc,ton_sau,ma_nv)
            VALUES (%s,%s,%s,%s,%s,%s) RETURNING ma_bien_dong""", (part, kind, reference, before, after, actor))["ma_bien_dong"]

    @staticmethod
    def incoming_average(stock, qty, cost):
        previous = stock["gia_von_binh_quan"]
        count = stock["so_luong_ton"]
        if cost is None or (count > 0 and previous is None):
            return None
        if count == 0:
            return cost
        return ((previous * count + cost * qty) / (count + qty)).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP)

    def purchase_many(self, supplier, lines, note, actor, paid=0, request=None):
        with transaction() as cur:
            one(cur, "SELECT ma_ncc FROM nha_cung_cap WHERE ma_ncc=%s AND dang_hoat_dong FOR SHARE", (supplier,))
            total = sum(qty * price for _, qty, price in lines)
            require(paid <= total, "Số tiền đã trả vượt tổng phiếu nhập.")
            if request is not None:
                linked = one(cur, "SELECT ma_psc FROM yeu_cau_nhap_sua_chua WHERE ma_yeu_cau=%s", (request,))
                self.lock_order(cur, linked["ma_psc"])
                cur.execute("SELECT ma_phu_tung FROM yeu_cau_nhap_sua_chua q JOIN chi_tiet_yeu_cau_nhap USING(ma_yeu_cau) WHERE q.ma_yeu_cau=%s AND q.ket_thuc_luc IS NULL", (request,))
                allowed_parts = {row["ma_phu_tung"] for row in cur.fetchall()}
                require(all(part in allowed_parts for part, _, _ in lines), "Yêu cầu đã kết thúc hoặc có phụ tùng ngoài yêu cầu.")
                cur.execute("UPDATE yeu_cau_nhap_sua_chua SET ma_ncc_du_kien=%s WHERE ma_yeu_cau=%s", (supplier, request))
            receipt = one(cur, """INSERT INTO phieu_nhap_kho (ma_ncc,ma_nv_kho,tong_tien_nhap,ghi_chu,da_thanh_toan)
                VALUES (%s,%s,%s,%s,%s) RETURNING ma_phieu_nhap""", (supplier, actor, total, note, paid))
            for part, qty, price in sorted(lines):
                stock = one(cur, "SELECT * FROM phu_tung WHERE ma_phu_tung=%s AND dang_hoat_dong FOR UPDATE", (part,))
                line = one(cur, """INSERT INTO chi_tiet_phieu_nhap (ma_phieu_nhap,ma_phu_tung,so_luong_nhap,
                    don_gia_nhap,thanh_tien) VALUES (%s,%s,%s,%s,%s) RETURNING ma_ctpn""",
                    (receipt["ma_phieu_nhap"], part, qty, price, qty * price))
                after = stock["so_luong_ton"] + qty
                average = self.incoming_average(stock, qty, price)
                cur.execute("""UPDATE phu_tung SET so_luong_ton=%s,don_gia_nhap_gan_nhat=%s,
                    gia_von_binh_quan=%s,moc_gia_von_luc=CASE WHEN %s IS NULL THEN NULL
                    ELSE COALESCE(moc_gia_von_luc,CURRENT_TIMESTAMP) END WHERE ma_phu_tung=%s""",
                    (after, price, average, average, part))
                movement = self.record_stock(cur, part, "NHAP", line["ma_ctpn"], stock["so_luong_ton"], after, actor)
                cur.execute("""UPDATE chi_tiet_phieu_nhap SET ma_bien_dong_nhap=%s,gia_nhap_truoc=%s,
                    gia_von_truoc=%s,moc_gia_von_truoc=%s WHERE ma_ctpn=%s""", (movement,
                    stock["don_gia_nhap_gan_nhat"], stock["gia_von_binh_quan"], stock["moc_gia_von_luc"], line["ma_ctpn"]))
                cur.execute("""INSERT INTO yeu_cau_nhap_phieu_nhap (ma_yeu_cau,ma_phieu_nhap)
                    SELECT q.ma_yeu_cau,%s FROM yeu_cau_nhap_sua_chua q
                    JOIN chi_tiet_yeu_cau_nhap d USING(ma_yeu_cau)
                    WHERE q.ket_thuc_luc IS NULL AND d.ma_phu_tung=%s ON CONFLICT DO NOTHING""",
                    (receipt["ma_phieu_nhap"], part))
            return receipt["ma_phieu_nhap"]

    def purchase_summary(self, supplier=None):
        with transaction() as cur:
            cur.execute("""SELECT n.*, c.ten_ncc,COALESCE(d.mat_hang,'') AS mat_hang,d.so_dong,
                n.tong_tien_nhap-n.da_thanh_toan AS con_no
                FROM phieu_nhap_kho n JOIN nha_cung_cap c USING(ma_ncc)
                LEFT JOIN LATERAL (SELECT string_agg(p.ten_phu_tung, ', ' ORDER BY p.ten_phu_tung) AS mat_hang,
                    COUNT(*) AS so_dong FROM chi_tiet_phieu_nhap d JOIN phu_tung p USING(ma_phu_tung)
                    WHERE d.ma_phieu_nhap=n.ma_phieu_nhap) d ON TRUE
                WHERE (%s::int IS NULL OR n.ma_ncc=%s) ORDER BY n.ma_phieu_nhap DESC""", (supplier, supplier))
            return cur.fetchall()

    def last_purchase_price(self, supplier, part):
        with transaction() as cur:
            cur.execute("""SELECT d.don_gia_nhap FROM chi_tiet_phieu_nhap d JOIN phieu_nhap_kho n USING(ma_phieu_nhap)
                WHERE n.ma_ncc=%s AND d.ma_phu_tung=%s AND n.huy_luc IS NULL
                ORDER BY n.ngay_nhap DESC,n.ma_phieu_nhap DESC,d.ma_ctpn DESC LIMIT 1""", (supplier,part))
            row = cur.fetchone()
            return row["don_gia_nhap"] if row else None

    def purchase_detail(self, receipt):
        with transaction() as cur:
            header = one(cur, """SELECT n.*,c.ten_ncc,v.ho_ten,n.tong_tien_nhap-n.da_thanh_toan AS con_no
                FROM phieu_nhap_kho n JOIN nha_cung_cap c USING(ma_ncc) JOIN nhan_vien v ON v.ma_nv=n.ma_nv_kho
                WHERE n.ma_phieu_nhap=%s""", (receipt,))
            cur.execute("""SELECT d.*,p.ten_phu_tung,p.don_vi_tinh,prior.don_gia_nhap AS gia_truoc
                FROM chi_tiet_phieu_nhap d JOIN phu_tung p USING(ma_phu_tung)
                LEFT JOIN LATERAL (SELECT x.don_gia_nhap FROM chi_tiet_phieu_nhap x JOIN phieu_nhap_kho n USING(ma_phieu_nhap)
                    WHERE x.ma_phu_tung=d.ma_phu_tung AND n.ma_ncc=%s AND n.huy_luc IS NULL
                    AND (n.ngay_nhap,n.ma_phieu_nhap)<(%s,%s) ORDER BY n.ngay_nhap DESC,n.ma_phieu_nhap DESC,x.ma_ctpn DESC LIMIT 1) prior ON TRUE
                WHERE d.ma_phieu_nhap=%s ORDER BY d.ma_ctpn""", (header["ma_ncc"],header["ngay_nhap"],receipt,receipt))
            return header, cur.fetchall()

    def update_purchase_payment(self, receipt, paid, actor):
        with transaction() as cur:
            current = one(cur, "SELECT * FROM phieu_nhap_kho WHERE ma_phieu_nhap=%s FOR UPDATE", (receipt,))
            require(current["huy_luc"] is None and paid <= current["tong_tien_nhap"], "Phiếu đã hủy hoặc số tiền vượt tổng phiếu.")
            require(current["da_thanh_toan"] is None or paid >= current["da_thanh_toan"], "Số tiền lũy kế không được giảm.")
            cur.execute("""UPDATE phieu_nhap_kho SET da_thanh_toan=%s,thanh_toan_luc=LOCALTIMESTAMP,ma_nv_thanh_toan=%s
                WHERE ma_phieu_nhap=%s""", (paid,actor,receipt))

    def cancel_purchase(self, receipt, reason, actor):
        with transaction() as cur:
            header = one(cur, "SELECT * FROM phieu_nhap_kho WHERE ma_phieu_nhap=%s FOR UPDATE", (receipt,))
            require(header["huy_luc"] is None and header["da_thanh_toan"] == 0,
                    "Chỉ hủy phiếu còn hiệu lực và đã xác nhận chưa trả tiền.")
            cur.execute("SELECT * FROM chi_tiet_phieu_nhap WHERE ma_phieu_nhap=%s ORDER BY ma_phu_tung", (receipt,))
            for line in cur.fetchall():
                part = line["ma_phu_tung"]
                stock = one(cur, "SELECT so_luong_ton FROM phu_tung WHERE ma_phu_tung=%s FOR UPDATE", (part,))
                movement = one(cur, "SELECT MAX(ma_bien_dong) AS id FROM bien_dong_kho WHERE ma_phu_tung=%s", (part,))["id"]
                require(line["ma_bien_dong_nhap"] is not None and movement == line["ma_bien_dong_nhap"],
                        "Không thể đảo phiếu cũ thiếu số liệu hoặc phụ tùng đã có biến động sau lần nhập.")
                before = stock["so_luong_ton"]
                after = before-line["so_luong_nhap"]
                cur.execute("""UPDATE phu_tung SET so_luong_ton=%s,don_gia_nhap_gan_nhat=%s,
                    gia_von_binh_quan=%s,moc_gia_von_luc=%s WHERE ma_phu_tung=%s""", (after,
                    line["gia_nhap_truoc"],line["gia_von_truoc"],line["moc_gia_von_truoc"],part))
                self.record_stock(cur, part, "HUY_NHAP", line["ma_ctpn"], before, after, actor)
            cur.execute("UPDATE phieu_nhap_kho SET huy_luc=LOCALTIMESTAMP,ma_nv_huy=%s,ly_do_huy=%s WHERE ma_phieu_nhap=%s",
                        (actor,reason,receipt))

    def purchases(self):
        with transaction() as cur:
            cur.execute("""SELECT n.ma_phieu_nhap,n.ngay_nhap,c.ten_ncc,p.ten_phu_tung,d.so_luong_nhap,
                d.don_gia_nhap,d.thanh_tien,n.tong_tien_nhap,n.ghi_chu FROM phieu_nhap_kho n
                JOIN nha_cung_cap c USING(ma_ncc) JOIN chi_tiet_phieu_nhap d USING(ma_phieu_nhap)
                JOIN phu_tung p USING(ma_phu_tung) ORDER BY n.ma_phieu_nhap DESC,d.ma_ctpn""")
            return cur.fetchall()

    def stock_count(self, part, expected, actual, note, opening_cost, actor):
        with transaction() as cur:
            stock = one(cur, "SELECT * FROM phu_tung WHERE ma_phu_tung=%s FOR UPDATE", (part,))
            before = stock["so_luong_ton"]
            require(before == expected, "Tồn kho đã thay đổi. Tải lại số tồn rồi kiểm kê lại.")
            if opening_cost is not None:
                require(stock["gia_von_binh_quan"] is None and actual > 0,
                        "Chỉ xác lập giá vốn khi chưa có giá vốn và tồn thực tế lớn hơn 0.")
            entry = one(cur, """INSERT INTO kiem_ke_kho (ma_phu_tung,ton_truoc,ton_thuc_te,ly_do,ma_nv_duyet,gia_von_xac_nhan)
                VALUES (%s,%s,%s,%s,%s,%s) RETURNING ma_kiem_ke""", (part, before, actual, note, actor, opening_cost))
            cur.execute("""UPDATE phu_tung SET so_luong_ton=%s,
                gia_von_binh_quan=COALESCE(%s,gia_von_binh_quan),
                moc_gia_von_luc=CASE WHEN %s IS NULL THEN moc_gia_von_luc ELSE CURRENT_TIMESTAMP END
                WHERE ma_phu_tung=%s""", (actual, opening_cost, opening_cost, part))
            self.record_stock(cur, part, "KIEM_KE", entry["ma_kiem_ke"], before, actual, actor)

    def stock_history(self):
        with transaction() as cur:
            cur.execute("""SELECT b.*,p.ten_phu_tung,n.ho_ten,b.ton_sau-b.ton_truoc AS chenh_lech
                FROM bien_dong_kho b JOIN phu_tung p USING(ma_phu_tung) JOIN nhan_vien n USING(ma_nv)
                ORDER BY b.ma_bien_dong DESC""")
            movements = cur.fetchall()
            cur.execute("""SELECT k.*,p.ten_phu_tung,n.ho_ten FROM kiem_ke_kho k
                JOIN phu_tung p USING(ma_phu_tung) JOIN nhan_vien n ON n.ma_nv=k.ma_nv_duyet
                ORDER BY k.ma_kiem_ke DESC""")
            return movements, cur.fetchall()

    def issue(self, order_id, quote_id, qty, actor):
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            require(p["trang_thai_sua_chua"] in (P.DA_DUYET_BAO_GIA, P.DANG_SUA_CHUA, P.CHO_PHU_TUNG), "Chỉ xuất kho cho phiếu đã duyệt, đang sửa hoặc chờ phụ tùng.")
            quote = one(cur, "SELECT * FROM chi_tiet_bao_gia_phu_tung WHERE ma_ctbg=%s AND ma_psc=%s AND da_duyet", (quote_id, order_id))
            self.issue_line(cur, order_id, quote, qty, actor)

    def issue_all(self, order_id, actor):
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            require(p["trang_thai_sua_chua"] in (P.DA_DUYET_BAO_GIA,P.DANG_SUA_CHUA,P.CHO_PHU_TUNG),
                    "Chỉ xuất kho cho phiếu đã duyệt.")
            cur.execute("""SELECT q.ma_phu_tung,q.don_gia_ban_du_kien,
                SUM(q.so_luong_du_kien)-COALESCE((SELECT SUM(v.so_luong_thuc_dung)
                FROM v_phu_tung_thuc_dung v JOIN chi_tiet_phu_tung_su_dung x USING(ma_ctpt)
                WHERE x.ma_psc=q.ma_psc AND x.ma_phu_tung=q.ma_phu_tung
                AND x.don_gia_ban_thoi_diem=q.don_gia_ban_du_kien),0) AS qty
                FROM chi_tiet_bao_gia_phu_tung q WHERE q.ma_psc=%s AND da_duyet
                GROUP BY q.ma_psc,q.ma_phu_tung,q.don_gia_ban_du_kien
                ORDER BY q.ma_phu_tung,q.don_gia_ban_du_kien""", (order_id,))
            lines = [r for r in cur.fetchall() if r["qty"]>0]
            for line in lines:
                self.issue_line(cur, order_id, line, int(line["qty"]), actor)
            return len({r["ma_phu_tung"] for r in lines})

    def issue_line(self, cur, order_id, quote, qty, actor):
        part_id = quote["ma_phu_tung"]
        stock = one(cur, "SELECT * FROM phu_tung WHERE ma_phu_tung=%s FOR UPDATE", (part_id,))
        require(stock["so_luong_ton"] >= qty, "Tồn kho không đủ. Hãy nhập thêm phụ tùng.")
        # Đơn giá báo giá của cùng một phụ tùng có thể khác nhau giữa các lần bổ sung.
        budget = one(cur, """SELECT COALESCE(SUM(so_luong_du_kien),0) AS n FROM chi_tiet_bao_gia_phu_tung
            WHERE ma_psc=%s AND ma_phu_tung=%s AND don_gia_ban_du_kien=%s AND da_duyet""",
                     (order_id, part_id, quote["don_gia_ban_du_kien"]))["n"]
        used = one(cur, """SELECT COALESCE(SUM(v.so_luong_thuc_dung),0) AS n FROM v_phu_tung_thuc_dung v
            JOIN chi_tiet_phu_tung_su_dung x USING(ma_ctpt) WHERE x.ma_psc=%s
            AND x.ma_phu_tung=%s AND x.don_gia_ban_thoi_diem=%s""", (order_id, part_id, quote["don_gia_ban_du_kien"]))["n"]
        require(used + qty <= budget, "Số lượng xuất vượt báo giá đã duyệt. Hãy lập bổ sung trước.")
        price = quote["don_gia_ban_du_kien"]
        cost = stock["gia_von_binh_quan"]
        issue = one(cur, """INSERT INTO chi_tiet_phu_tung_su_dung (ma_psc,ma_phu_tung,ma_nv_kho,so_luong_xuat,
            don_gia_ban_thoi_diem,don_gia_von_thoi_diem,thanh_tien,gia_von_bq_thoi_diem)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING ma_ctpt""",
            (order_id, part_id, actor, qty, price, cost if cost is not None else 0, qty * price, cost))
        after = stock["so_luong_ton"] - qty
        cur.execute("UPDATE phu_tung SET so_luong_ton=%s WHERE ma_phu_tung=%s", (after, part_id))
        self.record_stock(cur, part_id, "XUAT", issue["ma_ctpt"], stock["so_luong_ton"], after, actor)

    def return_part(self, order_id, issue_id, qty, note, actor):
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            require(p["trang_thai_sua_chua"] in (P.DA_DUYET_BAO_GIA, P.DANG_SUA_CHUA, P.CHO_PHU_TUNG,
                    P.CHO_DUYET_BO_SUNG, P.HOAN_THANH_KY_THUAT), "Phiếu không còn cho phép hoàn trả.")
            cur.execute("SELECT 1 FROM hoa_don WHERE ma_psc=%s AND NOT la_ban_nhap", (order_id,))
            require(cur.fetchone() is None, "Hóa đơn đã phát hành, không thể thay đổi phụ tùng.")
            self.record_return(cur, order_id, issue_id, qty, note, actor)
            if p["trang_thai_sua_chua"] == P.HOAN_THANH_KY_THUAT:
                self.save_invoice_draft(cur, order_id, actor)

    def record_return(self, cur, order_id, issue_id, qty, note, actor):
        issue = one(cur, "SELECT * FROM chi_tiet_phu_tung_su_dung WHERE ma_ctpt=%s AND ma_psc=%s FOR UPDATE", (issue_id, order_id))
        returned = one(cur, "SELECT COALESCE(SUM(so_luong_tra),0) AS n FROM hoan_tra_phu_tung WHERE ma_ctpt=%s", (issue_id,))["n"]
        require(returned + qty <= issue["so_luong_xuat"], "Hoàn trả vượt số lượng đã xuất còn lại.")
        part = issue["ma_phu_tung"]
        stock = one(cur, "SELECT * FROM phu_tung WHERE ma_phu_tung=%s FOR UPDATE", (part,))
        returned = one(cur, """INSERT INTO hoan_tra_phu_tung (ma_ctpt,ma_nv_kho,so_luong_tra,ly_do)
            VALUES (%s,%s,%s,%s) RETURNING ma_hoan_tra""", (issue_id, actor, qty, note))
        after = stock["so_luong_ton"] + qty
        average = self.incoming_average(stock, qty, issue["gia_von_bq_thoi_diem"])
        cur.execute("""UPDATE phu_tung SET so_luong_ton=%s,gia_von_binh_quan=%s,
            moc_gia_von_luc=CASE WHEN %s IS NULL THEN NULL ELSE COALESCE(moc_gia_von_luc,CURRENT_TIMESTAMP) END
            WHERE ma_phu_tung=%s""", (after, average, average, part))
        self.record_stock(cur, part, "HOAN_TRA", returned["ma_hoan_tra"], stock["so_luong_ton"], after, actor)

    @staticmethod
    def actual_totals(cur, order_id):
        return one(cur, """SELECT
            (SELECT COALESCE(SUM(tien_tinh),0) FROM v_tien_cong_tinh WHERE ma_psc=%s) AS services,
            (SELECT COALESCE(SUM(thanh_tien_thuc),0) FROM v_phu_tung_thuc_dung WHERE ma_psc=%s) AS parts""", (order_id, order_id))

    def save_invoice_draft(self, cur, order_id, actor):
        totals = self.actual_totals(cur, order_id)
        subtotal = totals["services"] + totals["parts"]
        tax = one(cur, "SELECT vat_mac_dinh FROM cau_hinh_hoa_don WHERE id")["vat_mac_dinh"]
        vat = invoice_vat(subtotal, 0, tax)
        cur.execute("""INSERT INTO hoa_don (ma_psc,ma_nv_lap,tong_tien_hang,tien_giam_gia,thue_suat,thue_vat,
            tong_thanh_toan,trang_thai_thanh_toan,la_ban_nhap) VALUES (%s,%s,%s,0,%s,%s,%s,%s,TRUE)
            ON CONFLICT (ma_psc) DO UPDATE SET tong_tien_hang=EXCLUDED.tong_tien_hang,
            thue_suat=EXCLUDED.thue_suat,thue_vat=EXCLUDED.thue_vat,tong_thanh_toan=EXCLUDED.tong_thanh_toan
            WHERE hoa_don.la_ban_nhap""", (order_id, actor, subtotal, tax, vat, subtotal+vat, HD.CHUA_THANH_TOAN.value))

    def invoice(self, order_id, discount, tax, actor):
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            self.require_invoiceable(cur, p)
            totals = self.actual_totals(cur, order_id)
            subtotal = totals["services"] + totals["parts"]
            require(discount <= subtotal, "Giảm giá không được vượt tiền hàng.")
            settings = one(cur, "SELECT * FROM cau_hinh_hoa_don WHERE id FOR SHARE")
            if tax is None:
                tax = settings["vat_mac_dinh"]
            cur.execute("""SELECT ma_duyet FROM duyet_giam_gia WHERE ma_psc=%s AND trang_thai='DA_DUYET'
                AND tien_hang=%s AND tien_giam=%s AND thue_suat=%s""", (order_id, subtotal, discount, tax))
            approval = cur.fetchone()
            require(discount * 100 <= subtotal * settings["nguong_giam_pct"] or approval is not None,
                    "Mức giảm vượt ngưỡng. Gửi đề nghị và chờ chủ garage duyệt đúng mức giảm trước khi lập hóa đơn.")
            vat = invoice_vat(subtotal, discount, tax)
            total = subtotal - discount + vat
            status = HD.DA_THANH_TOAN if total == 0 else HD.CHUA_THANH_TOAN
            invoice = one(cur, """INSERT INTO hoa_don (ma_psc,ma_nv_lap,tong_tien_hang,tien_giam_gia,
                thue_suat,thue_vat,tong_thanh_toan,trang_thai_thanh_toan,ma_duyet_giam,la_ban_nhap)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,FALSE)
                ON CONFLICT (ma_psc) DO UPDATE SET ma_nv_lap=EXCLUDED.ma_nv_lap,ngay_lap_hd=LOCALTIMESTAMP,
                    tong_tien_hang=EXCLUDED.tong_tien_hang,tien_giam_gia=EXCLUDED.tien_giam_gia,
                    thue_suat=EXCLUDED.thue_suat,thue_vat=EXCLUDED.thue_vat,tong_thanh_toan=EXCLUDED.tong_thanh_toan,
                    trang_thai_thanh_toan=EXCLUDED.trang_thai_thanh_toan,ma_duyet_giam=EXCLUDED.ma_duyet_giam,la_ban_nhap=FALSE
                WHERE hoa_don.la_ban_nhap RETURNING ma_hoa_don""",
                (order_id, actor, subtotal, discount, tax, vat, total, status.value,
                 approval["ma_duyet"] if approval else None))
            cur.execute("UPDATE phieu_sua_chua SET tong_tien_dich_vu=%s,tong_tien_phu_tung=%s WHERE ma_psc=%s", (totals["services"], totals["parts"], order_id))
            if total == 0:
                self.change_state(cur, p, P.CHO_BAN_GIAO, actor, "Hóa đơn bằng 0, chờ giao xe")
            return invoice["ma_hoa_don"]

    def invoice_settings(self):
        with transaction() as cur:
            return one(cur, "SELECT c.*,n.ho_ten AS nguoi_sua FROM cau_hinh_hoa_don c LEFT JOIN nhan_vien n ON n.ma_nv=c.ma_nv_sua WHERE id")

    def save_labor_rate(self, rate, actor):
        with transaction() as cur:
            cur.execute("UPDATE cau_hinh_hoa_don SET don_gia_gio_tho=%s,ma_nv_sua=%s,sua_luc=LOCALTIMESTAMP WHERE id", (rate,actor))
            self.audit(cur, actor, "Cập nhật đơn giá giờ thợ", str(rate))

    @staticmethod
    def audit(cur, actor, action, reference):
        cur.execute("INSERT INTO nhat_ky_garage(ma_nv,thao_tac,tham_chieu) VALUES (%s,%s,%s)", (actor,action,reference))

    def log_export(self, catalog, count, actor):
        with transaction() as cur:
            self.audit(cur, actor, "Xuất Excel danh mục", f"{catalog}: {count} dòng")

    def reconcile_cash(self, day, counted, actor):
        with transaction() as cur:
            expected = one(cur, """SELECT COALESCE(SUM(so_tien_thu),0) AS amount FROM thanh_toan
                WHERE ngay_thanh_toan >= %s AND ngay_thanh_toan < %s::date+1 AND phuong_thuc=%s""",
                (day,day,PhuongThucThanhToan.TIEN_MAT.value))["amount"]
            diff = counted-expected
            self.audit(cur,actor,"Đối chiếu tiền mặt",f"{day}: ghi sổ {expected}; thực đếm {counted}; chênh {diff}")
            return expected,diff

    def save_invoice_settings(self, vat, threshold, actor):
        with transaction() as cur:
            cur.execute("""UPDATE cau_hinh_hoa_don SET vat_mac_dinh=%s,nguong_giam_pct=%s,ma_nv_sua=%s,
                sua_luc=CURRENT_TIMESTAMP WHERE id""", (vat, threshold, actor))
            self.audit(cur, actor, "Cập nhật VAT và giảm giá", f"VAT {vat}; ngưỡng {threshold}")

    def request_discount(self, order_id, amount, tax, note, actor):
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            self.require_invoiceable(cur, p)
            totals = self.actual_totals(cur, order_id)
            subtotal = totals["services"] + totals["parts"]
            settings = one(cur, "SELECT nguong_giam_pct FROM cau_hinh_hoa_don WHERE id FOR SHARE")
            require(amount <= subtotal, "Giảm giá không được vượt tiền hàng.")
            require(amount * 100 > subtotal * settings["nguong_giam_pct"],
                    "Mức giảm trong ngưỡng, có thể lập hóa đơn ngay.")
            cur.execute("UPDATE duyet_giam_gia SET trang_thai='THAY_THE' WHERE ma_psc=%s AND trang_thai<>'THAY_THE'", (order_id,))
            cur.execute("""INSERT INTO duyet_giam_gia (ma_psc,tien_hang,tien_giam,thue_suat,ly_do,ma_nv_yeu_cau)
                VALUES (%s,%s,%s,%s,%s,%s)""", (order_id, subtotal, amount, tax, note, actor))

    def approve_discount(self, order_id, request_id, actor):
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            self.require_invoiceable(cur, p)
            request = one(cur, """SELECT * FROM duyet_giam_gia WHERE ma_psc=%s AND ma_duyet=%s
                AND trang_thai='CHO_DUYET'""", (order_id, request_id))
            totals = self.actual_totals(cur, order_id)
            require(totals["services"] + totals["parts"] == request["tien_hang"],
                    "Tiền hàng đã đổi. Cần gửi đề nghị giảm giá mới.")
            cur.execute("""UPDATE duyet_giam_gia SET trang_thai='DA_DUYET',ma_nv_duyet=%s,
                duyet_luc=CURRENT_TIMESTAMP WHERE ma_duyet=%s""", (actor, request_id))

    @staticmethod
    def require_invoiceable(cur, p):
        require(p["trang_thai_sua_chua"] in (P.HOAN_THANH_KY_THUAT, P.DUNG_SUA_CHUA),
                "Chỉ lập hóa đơn sau nghiệm thu hoặc chốt dừng sửa.")
        cur.execute("SELECT 1 FROM hoa_don WHERE ma_psc=%s AND NOT la_ban_nhap", (p["ma_psc"],))
        require(cur.fetchone() is None, "Phiếu đã có hóa đơn.")

    def invoices(self):
        with transaction() as cur:
            cur.execute("""SELECT hd.ma_hoa_don,hd.ma_psc,hd.ma_nv_lap,hd.ngay_lap_hd,hd.tong_tien_hang,
                hd.tien_giam_gia,hd.thue_suat,hd.thue_vat,hd.tong_thanh_toan,hd.trang_thai_thanh_toan,
                hd.han_tra,hd.ma_duyet_giam,v.tong_da_thu,v.so_con_no,tn.bien_so,kh.ma_kh,kh.ho_ten,kh.so_dien_thoai,
                n.ho_ten AS nguoi_duyet_giam, dg.duyet_luc AS duyet_giam_luc,
                CASE WHEN v.so_con_no>0 THEN GREATEST(0,CURRENT_DATE-hd.ngay_lap_hd::date) END AS tuoi_no,
                CASE WHEN v.so_con_no<=0 THEN 'Đã tất toán'
                     WHEN hd.han_tra IS NULL THEN 'Chưa có hẹn trả'
                     WHEN hd.han_tra<CURRENT_DATE THEN 'Quá hạn' ELSE 'Trong hạn' END AS tinh_trang_no
                FROM hoa_don hd JOIN v_cong_no_hoa_don v USING(ma_hoa_don)
                JOIN phieu_sua_chua p ON p.ma_psc=hd.ma_psc JOIN phieu_tiep_nhan tn USING(ma_phieu_tn)
                JOIN khach_hang kh ON kh.ma_kh=tn.ma_kh_tiep_nhan
                LEFT JOIN duyet_giam_gia dg ON dg.ma_duyet=hd.ma_duyet_giam
                LEFT JOIN nhan_vien n ON n.ma_nv=dg.ma_nv_duyet ORDER BY hd.ma_hoa_don DESC""")
            return cur.fetchall()

    def payments(self, invoice_id):
        with transaction() as cur:
            cur.execute("""SELECT t.*,nv.ho_ten FROM thanh_toan t JOIN nhan_vien nv ON nv.ma_nv=t.ma_nv_thu
                WHERE ma_hoa_don=%s ORDER BY ma_thanh_toan""", (invoice_id,))
            return cur.fetchall()

    def pay(self, invoice_id, amount, method, note, actor):
        with transaction() as cur:
            identity = one(cur, "SELECT ma_psc FROM hoa_don WHERE ma_hoa_don=%s", (invoice_id,))
            p = self.lock_order(cur, identity["ma_psc"])
            hd = one(cur, "SELECT * FROM hoa_don WHERE ma_hoa_don=%s FOR UPDATE", (invoice_id,))
            require(not hd["la_ban_nhap"], "Cần chốt hóa đơn trước khi thu tiền.")
            paid = one(cur, "SELECT COALESCE(SUM(so_tien_thu),0) AS n FROM thanh_toan WHERE ma_hoa_don=%s", (invoice_id,))["n"]
            require(amount <= hd["tong_thanh_toan"] - paid, "Số tiền thu vượt số còn nợ.")
            cur.execute("INSERT INTO thanh_toan (ma_hoa_don,ma_nv_thu,so_tien_thu,phuong_thuc,ghi_chu) VALUES (%s,%s,%s,%s,%s)", (invoice_id, actor, amount, method, note))
            done = paid + amount == hd["tong_thanh_toan"]
            cur.execute("UPDATE hoa_don SET trang_thai_thanh_toan=%s WHERE ma_hoa_don=%s", ((HD.DA_THANH_TOAN if done else HD.THANH_TOAN_MOT_PHAN).value, invoice_id))
            if done:
                cur.execute("SELECT 1 FROM giao_xe WHERE ma_psc=%s", (p["ma_psc"],))
                delivered = cur.fetchone() is not None or p["da_giao_theo_phien_ban_cu"]
                self.change_state(cur, p, P.DA_DONG if delivered else P.CHO_BAN_GIAO, actor,
                    "Đã giao xe và thanh toán đầy đủ" if delivered else "Đã thu đủ, chờ giao xe")
                if delivered:
                    schedule_maintenance(cur, p["ma_psc"])
                    self.close_intake(cur, p)

    def deliver_debt(self, invoice_id, actor, note):
        with transaction() as cur:
            hd = one(cur, "SELECT ma_psc FROM hoa_don WHERE ma_hoa_don=%s", (invoice_id,))
            p = self.lock_order(cur, hd["ma_psc"])
            require(p["trang_thai_sua_chua"] in (P.HOAN_THANH_KY_THUAT, P.DUNG_SUA_CHUA),
                    "Phiếu phải được nghiệm thu hoặc chốt dừng sửa, và chưa bàn giao.")
            cur.execute("SELECT so_con_no FROM v_cong_no_hoa_don WHERE ma_hoa_don=%s", (invoice_id,))
            debt = cur.fetchone()
            require(debt is not None and debt["so_con_no"] > 0, "Hóa đơn phải được chốt và còn nợ.")
            cur.execute("SELECT 1 FROM duyet_giao_no WHERE ma_psc=%s", (p["ma_psc"],))
            require(cur.fetchone() is None, "Chủ garage đã duyệt giao xe còn nợ.")
            cur.execute("INSERT INTO duyet_giao_no (ma_psc,ma_nv_duyet,ly_do) VALUES (%s,%s,%s)",
                        (p["ma_psc"], actor, note))

    def handover(self, order_id, recipient, odo, actor, signature=None, maintenance_months=6):
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            require(p["trang_thai_sua_chua"] in (P.HOAN_THANH_KY_THUAT, P.DUNG_SUA_CHUA, P.CHO_BAN_GIAO),
                    "Phiếu chưa sẵn sàng bàn giao hoặc xe đã giao.")
            intake = one(cur, "SELECT bien_so,so_odo FROM phieu_tiep_nhan WHERE ma_phieu_tn=%s", (p["ma_phieu_tn"],))
            one(cur, "SELECT bien_so FROM xe WHERE bien_so=%s FOR UPDATE", (intake["bien_so"],))
            require(odo >= intake["so_odo"], "ODO ra không được nhỏ hơn ODO nhận xe.")
            cur.execute("SELECT so_con_no FROM v_cong_no_hoa_don WHERE ma_psc=%s", (order_id,))
            invoice = cur.fetchone()
            require(invoice is not None, "Cần lập hóa đơn trước khi giao xe.")
            debt = invoice["so_con_no"]
            if debt > 0:
                cur.execute("SELECT 1 FROM duyet_giao_no WHERE ma_psc=%s", (order_id,))
                require(cur.fetchone() is not None, "Cần chủ garage duyệt giao xe còn nợ.")
            cur.execute("""INSERT INTO giao_xe (ma_psc,nguoi_nhan,ma_nv_giao,odo_ra,chu_ky_nguoi_nhan,ky_bao_duong_thang)
                VALUES (%s,%s,%s,%s,%s,%s)""", (order_id, recipient, actor, odo, signature, maintenance_months))
            if not debt:
                schedule_maintenance(cur, order_id)
            self.change_state(cur, p, P.DA_GIAO_CON_NO if debt else P.DA_DONG, actor,
                              "Giao xe cho " + recipient)
            self.close_intake(cur, p)

    def set_due_date(self, invoice_id, due):
        with transaction() as cur:
            invoice = one(cur, "SELECT ngay_lap_hd::date AS created FROM hoa_don WHERE ma_hoa_don=%s FOR UPDATE",
                          (invoice_id,))
            debt = one(cur, "SELECT so_con_no FROM v_cong_no_hoa_don WHERE ma_hoa_don=%s", (invoice_id,))
            require(debt["so_con_no"] > 0, "Hóa đơn đã tất toán.")
            require(due is None or due >= invoice["created"], "Hạn trả không được trước ngày lập hóa đơn.")
            cur.execute("UPDATE hoa_don SET han_tra=%s WHERE ma_hoa_don=%s", (due, invoice_id))

    def repair_clock(self):
        with transaction() as cur:
            return one(cur, "SELECT clock_timestamp()::timestamp AS now")["now"]

    @staticmethod
    def validate_delivery_time(cur, due, confirmed):
        if due is None:
            return
        now = one(cur, "SELECT clock_timestamp()::timestamp AS now")["now"]
        require(due >= now, "Giờ hẹn giao không được nằm trong quá khứ.")
        if (due - now).total_seconds() < 3600 and not confirmed:
            raise XacNhanHenGan("Thời gian hẹn giao dưới 1 giờ, bạn có chắc chắn muốn lưu?")

    def set_handover_schedule(self, order_id, due, priority, confirmed=False):
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            cur.execute("SELECT 1 FROM hoa_don WHERE ma_psc=%s", (order_id,))
            require(p["trang_thai_sua_chua"] in SCHEDULABLE and cur.fetchone() is None,
                    "Hẹn giao chỉ chỉnh được trước khi nghiệm thu hoặc lập hóa đơn.")
            self.validate_delivery_time(cur, due, confirmed)
            cur.execute("""UPDATE phieu_sua_chua SET hen_giao_luc=%s,hen_giao_goc_luc=%s,muc_uu_tien=%s,
                cap_nhat_hen_luc=LOCALTIMESTAMP WHERE ma_psc=%s""",
                        (due, due, priority, order_id))

    def warranty(self, order_id, kind, line, months, km):
        table, key = (("chi_tiet_dich_vu", "ma_ctdv") if kind == "service"
                      else ("chi_tiet_phu_tung_su_dung", "ma_ctpt"))
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            require(p["trang_thai_sua_chua"] not in (P.DA_DONG,P.DA_HUY,P.DA_GIAO_CON_NO),
                    "Chỉ cập nhật bảo hành trước khi bàn giao.")
            query = sql.SQL("""UPDATE {} SET bao_hanh_thang=%s,bao_hanh_km=%s WHERE ma_psc=%s AND {}=%s {}
                RETURNING {}""").format(sql.Identifier(table), sql.Identifier(key),
                    sql.SQL("AND da_duyet") if kind == "service" else sql.SQL(""), sql.Identifier(key))
            one(cur, query, (months, km, order_id, line))

    def attachment(self, order_id, evidence_id=None):
        with transaction() as cur:
            if evidence_id is None:
                return one(cur, """SELECT 'chu-ky.png' AS ten_tep,'image/png' AS dinh_dang,chu_ky_nguoi_nhan AS noi_dung
                    FROM giao_xe WHERE ma_psc=%s AND chu_ky_nguoi_nhan IS NOT NULL""", (order_id,))
            return one(cur, """SELECT ten_tep,dinh_dang,noi_dung FROM bang_chung_sua_chua
                WHERE ma_psc=%s AND ma_bang_chung=%s""", (order_id, evidence_id))

    def users(self):
        with transaction() as cur:
            cur.execute("""SELECT nv.*,tk.ma_tk,tk.ten_dang_nhap,tk.ma_vai_tro,tk.trang_thai_khoa,vt.ten_vai_tro
                FROM nhan_vien nv JOIN tai_khoan tk USING(ma_nv) JOIN vai_tro vt USING(ma_vai_tro) ORDER BY nv.ma_nv""")
            return cur.fetchall()

    def save_user(self, data, password_hash, actor, user_id=None):
        with transaction() as cur:
            # Ngăn hai chủ garage đồng thời vô hiệu hóa người chủ còn lại.
            cur.execute("SELECT pg_advisory_xact_lock(43762019)")
            if user_id is None:
                nv = one(cur, "INSERT INTO nhan_vien (ho_ten,so_dien_thoai,email,trang_thai_lam_viec) VALUES (%s,%s,%s,%s) RETURNING ma_nv",
                         (data["ho_ten"], data["so_dien_thoai"], data["email"], data["trang_thai_lam_viec"]))
                user_id = nv["ma_nv"]
                cur.execute("INSERT INTO tai_khoan (ma_nv,ma_vai_tro,ten_dang_nhap,mat_khau_hash,trang_thai_khoa) VALUES (%s,%s,%s,%s,%s)",
                            (user_id, data["ma_vai_tro"], data["ten_dang_nhap"], password_hash, data["trang_thai_khoa"]))
            else:
                old = one(cur, "SELECT * FROM tai_khoan WHERE ma_nv=%s FOR UPDATE", (user_id,))
                if user_id == actor:
                    require(data["trang_thai_lam_viec"] and not data["trang_thai_khoa"] and data["ma_vai_tro"] == old["ma_vai_tro"], "Không thể tự khóa, cho nghỉ việc hoặc đổi vai trò của mình.")
                role = one(cur, "SELECT ten_vai_tro FROM vai_tro WHERE ma_vai_tro=%s", (data["ma_vai_tro"],))
                if role["ten_vai_tro"] != "CHU_GARAGE" or data["trang_thai_khoa"] or not data["trang_thai_lam_viec"]:
                    owners = one(cur, """SELECT COUNT(*) AS n FROM tai_khoan t JOIN nhan_vien n USING(ma_nv)
                        JOIN vai_tro v USING(ma_vai_tro) WHERE ten_vai_tro='CHU_GARAGE'
                        AND NOT trang_thai_khoa AND trang_thai_lam_viec AND ma_nv<>%s""", (user_id,))
                    require(owners["n"] > 0, "Phải giữ ít nhất một tài khoản chủ garage đang hoạt động.")
                cur.execute("UPDATE nhan_vien SET ho_ten=%s,so_dien_thoai=%s,email=%s,trang_thai_lam_viec=%s WHERE ma_nv=%s",
                            (data["ho_ten"], data["so_dien_thoai"], data["email"], data["trang_thai_lam_viec"], user_id))
                cur.execute("UPDATE tai_khoan SET ten_dang_nhap=%s,ma_vai_tro=%s,trang_thai_khoa=%s WHERE ma_nv=%s",
                            (data["ten_dang_nhap"], data["ma_vai_tro"], data["trang_thai_khoa"], user_id))
                if password_hash:
                    cur.execute("UPDATE tai_khoan SET mat_khau_hash=%s WHERE ma_nv=%s", (password_hash, user_id))
            return user_id

    def report(self, start, end, comparison_period=None):
        with transaction() as cur:
            return load_report(cur, start, end, comparison_period)

    def report_day(self):
        with transaction() as cur:
            return one(cur, "SELECT CURRENT_DATE AS today")["today"]

    def record_labor_cost(self, invoice_id, amount, note, actor):
        with transaction() as cur:
            one(cur, """UPDATE hoa_don SET chi_phi_cong=%s,ghi_chu_chi_phi_cong=%s,
                ma_nv_ghi_chi_phi_cong=%s,ghi_chi_phi_luc=CURRENT_TIMESTAMP
                WHERE ma_hoa_don=%s AND NOT la_ban_nhap RETURNING ma_hoa_don""", (amount, note, actor, invoice_id))
            self.audit(cur, actor, "Ghi chi phí công", f"Hóa đơn {invoice_id}: {amount}")

    def car_history_summary(self, bien_so):
        """Lấy lịch sử sửa chữa gần nhất và các gợi ý bảo dưỡng định kỳ."""
        with transaction() as cur:
            cur.execute("""SELECT p.ma_psc, tn.ngay_tiep_nhan, tn.so_odo, p.trang_thai_sua_chua,
                                 p.tong_tien_dich_vu + p.tong_tien_phu_tung AS tong_tien,
                                 tn.tinh_trang_ban_dau
                          FROM phieu_tiep_nhan tn
                          JOIN phieu_sua_chua p USING(ma_phieu_tn)
                          WHERE tn.bien_so=%s
                          ORDER BY tn.ngay_tiep_nhan DESC LIMIT 5""", (bien_so,))
            orders = cur.fetchall()
            cur.execute("""SELECT d.ten_dich_vu FROM chi_tiet_dich_vu c
                          JOIN dich_vu d USING(ma_dich_vu)
                          JOIN phieu_sua_chua p USING(ma_psc)
                          JOIN phieu_tiep_nhan tn USING(ma_phieu_tn)
                          WHERE tn.bien_so=%s AND c.da_duyet
                          ORDER BY c.ma_ctdv DESC LIMIT 6""", (bien_so,))
            services = [r["ten_dich_vu"] for r in cur.fetchall()]
            return {"orders": orders, "services": services}

    def save_quote_version(self, order_id, actor, note=""):
        """Lưu snapshot phiên bản báo giá hiện tại vào DB."""
        with transaction() as cur:
            p = self.lock_order(cur, order_id)
            cur.execute("""SELECT s.ma_ctdv, d.ten_dich_vu, s.so_luong, s.don_gia_cong_thoi_diem AS don_gia,
                                 s.thanh_tien, s.da_duyet, COALESCE(s.giam_gia, 0) AS giam_gia
                          FROM chi_tiet_dich_vu s
                          JOIN dich_vu d USING(ma_dich_vu) WHERE s.ma_psc=%s""", (order_id,))
            services = cur.fetchall()
            cur.execute("""SELECT b.ma_ctbg, pt.ten_phu_tung, b.so_luong_du_kien AS so_luong,
                                 b.don_gia_ban_du_kien AS don_gia, b.thanh_tien_du_kien AS thanh_tien,
                                 b.da_duyet, COALESCE(b.giam_gia, 0) AS giam_gia
                          FROM chi_tiet_bao_gia_phu_tung b
                          JOIN phu_tung pt USING(ma_phu_tung) WHERE b.ma_psc=%s""", (order_id,))
            parts = cur.fetchall()
            cur.execute("SELECT COALESCE(MAX(so_phien_ban), 0) + 1 AS ver FROM phien_ban_bao_gia WHERE ma_psc=%s", (order_id,))
            ver = cur.fetchone()["ver"]
            import json
            snapshot = {"services": [dict(r) for r in services], "parts": [dict(r) for r in parts]}
            for lst in (snapshot["services"], snapshot["parts"]):
                for itm in lst:
                    for k, v in itm.items():
                        if isinstance(v, Decimal):
                            itm[k] = float(v)
            total = sum(Decimal(str(r["thanh_tien"])) for r in services) + sum(Decimal(str(r["thanh_tien"])) for r in parts)
            cur.execute("""INSERT INTO phien_ban_bao_gia (ma_psc, so_phien_ban, ma_nv, tong_cong, ghi_chu, du_lieu_json)
                          VALUES (%s, %s, %s, %s, %s, %s) RETURNING so_phien_ban""",
                       (order_id, ver, actor, total, note, json.dumps(snapshot, ensure_ascii=False)))
            return ver

    def quote_versions(self, order_id):
        """Lấy danh sách các phiên bản báo giá đã lưu."""
        with transaction() as cur:
            cur.execute("""SELECT v.ma_phien_ban, v.so_phien_ban, v.tao_luc, v.tong_cong, v.ghi_chu,
                                 nv.ho_ten AS nguoi_tao, v.du_lieu_json
                          FROM phien_ban_bao_gia v
                          LEFT JOIN nhan_vien nv ON v.ma_nv = nv.ma_nv
                          WHERE v.ma_psc=%s ORDER BY v.so_phien_ban DESC""", (order_id,))
            return cur.fetchall()
