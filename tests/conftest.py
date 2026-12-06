"""Mọi test dùng schema PostgreSQL riêng, không sửa dữ liệu đang dùng."""
from pathlib import Path
import uuid

import psycopg2
from psycopg2 import sql
import pytest

import db.connection as database
from controllers.ctrl_garage import CtrlGarage
from controllers.ctrl_xac_thuc import CtrlXacThuc
from db.migrate import migrate
from models.nghiem_thu import CHECKLIST


def database_today():
    with database.giao_dich() as cur:
        cur.execute("SELECT CURRENT_DATE AS today")
        return cur.fetchone()["today"]


@pytest.fixture(scope="session", autouse=True)
def isolated_database():
    original = database.ket_noi
    schema = "garage_test_" + uuid.uuid4().hex
    admin = original()
    admin.autocommit = True
    with admin.cursor() as cur:
        cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))

    def connect():
        conn = original()
        with conn.cursor() as cur:
            cur.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
        conn.commit()
        return conn

    patch = pytest.MonkeyPatch()
    try:
        connection = connect()
        connection.autocommit = True
        try:
            with connection.cursor() as cur:
                root = Path(__file__).resolve().parents[1]
                for name in ("schema.sql", "seed.sql"):
                    cur.execute((root / "db" / name).read_text(encoding="utf-8"))
        finally:
            connection.close()
        patch.setattr(database, "ket_noi", connect)
        migrate()
        yield schema
    finally:
        patch.undo()
        # Chỉ xóa namespace ngẫu nhiên do chính fixture này tạo ra.
        assert schema.startswith("garage_test_") and len(schema) == 44
        with admin.cursor() as cur:
            cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
        admin.close()


@pytest.fixture(scope="session")
def actors(isolated_database):
    auth = CtrlXacThuc()
    return {name: CtrlGarage(auth.dang_nhap(name, "123456")) for name in ("chu", "tiepnhan", "ktv1", "ktv2", "kho")}


@pytest.fixture
def job(actors):
    owner = actors["chu"]
    token = uuid.uuid4()
    customer = owner.save_catalog("khach_hang", {
        "ho_ten": "Khách kiểm thử", "so_dien_thoai": "09" + str(token.int % 10**10).zfill(10), "email": "test@example.com"})
    plate = "TEST-" + token.hex[:8].upper()
    owner.save_catalog("xe", {"bien_so": plate, "ma_kh": customer,
        "ma_hang_xe": owner.options("hang_xe")[0]["id"], "doi_xe": "Xe test"})
    service = owner.save_catalog("dich_vu", {"ten_dich_vu": "Dịch vụ kiểm thử", "don_gia_cong_hien_tai": 100000, "dang_hoat_dong": True})
    part = owner.save_catalog("phu_tung", {"ten_phu_tung": "Phụ tùng kiểm thử", "don_vi_tinh": "cái",
        "muc_ton_toi_thieu": 2, "don_gia_ban_hien_tai": 50000, "dang_hoat_dong": True})
    supplier = owner.options("nha_cung_cap")[0]["id"]
    order = owner.receive(plate, 1000, "Kiểm tra tiếng ồn", fuel_level="1/2 bình")
    return {"owner": owner, "order": order, "plate": plate, "customer": customer,
            "service": service, "part": part, "supplier": supplier}


def approve(job, qty=2):
    c, order = job["owner"], job["order"]
    c.diagnosis(order, "Hỏng phụ tùng, cần thay mới")
    c.add_quote(order, "service", job["service"], 1)
    c.add_quote(order, "part", job["part"], qty)
    c.quote_action(order, "send")
    c.quote_action(order, "approve", "Khách đồng ý")
    return c.detail(order)


def finish(job, actors):
    c, order = job["owner"], job["order"]
    detail = approve(job)
    c.purchase(job["supplier"], job["part"], 5, 30000)
    c.issue(order, detail["parts"][0]["ma_ctbg"], 2)
    line = detail["services"][0]["ma_ctdv"]
    c.task_action(order, line, "assign", actors["ktv1"].phien.ma_nv)
    actors["ktv1"].task_action(order, line, "start")
    actors["ktv1"].task_action(order, line, "complete")
    c.repair_action(order, "finish", {key: True for key, _ in CHECKLIST})
    return c.detail(order)
