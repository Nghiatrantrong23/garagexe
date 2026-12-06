"""Benchmark nghiệp vụ chính trên PostgreSQL test schema."""
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import date
from io import StringIO
from pathlib import Path
from time import perf_counter

from psycopg2.extras import execute_values

from db.connection import giao_dich
from tests.conftest import finish


RESULT_FILE = Path(__file__).with_name("performance_results.csv")


def _record(name, rows, elapsed, threshold):
    existing = {}
    if RESULT_FILE.exists():
        with RESULT_FILE.open(encoding="utf-8-sig", newline="") as stream:
            existing = {row["kich_ban"]: row for row in csv.DictReader(stream)}
    existing[name] = {
        "kich_ban": name,
        "so_dong_hoac_giao_dich": rows,
        "thoi_gian_giay": f"{elapsed:.6f}",
        "nguong_giay": f"{threshold:.3f}",
        "ket_qua": "DAT" if elapsed < threshold else "KHONG_DAT",
    }
    with RESULT_FILE.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=[
            "kich_ban", "so_dong_hoac_giao_dich", "thoi_gian_giay", "nguong_giay", "ket_qua",
        ])
        writer.writeheader()
        writer.writerows(existing[key] for key in sorted(existing))


def test_query_more_than_500_inventory_rows_under_half_second(actors):
    owner = actors["chu"]
    prefix = "BENCH_PT_"
    rows = [(f"{prefix}{index:04d}", "cái", 0, 0, 0, False) for index in range(520)]
    try:
        with giao_dich() as cur:
            execute_values(cur, """INSERT INTO phu_tung
                (ten_phu_tung,don_vi_tinh,so_luong_ton,muc_ton_toi_thieu,don_gia_ban_hien_tai,dang_hoat_dong)
                VALUES %s""", rows)
        started = perf_counter()
        result = owner.catalog("phu_tung")
        elapsed = perf_counter() - started
        assert sum(1 for row in result if row["ten_phu_tung"].startswith(prefix)) == 520
        _record("Truy vấn danh sách kho 500+ dòng", 520, elapsed, 0.5)
        assert elapsed < 0.5
    finally:
        with giao_dich() as cur:
            cur.execute("DELETE FROM phu_tung WHERE ten_phu_tung LIKE %s", (prefix + "%",))


def test_monthly_revenue_report_and_csv_export_under_one_second(actors):
    owner = actors["chu"]
    today = owner.report_day()
    started = perf_counter()
    report = owner.report(date(today.year, today.month, 1), today)
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["Ngày", "Số hóa đơn", "Doanh thu hóa đơn", "Thực thu"])
    for row in report["daily"]:
        writer.writerow([row["ngay"], row["so_hoa_don"], row["tien_hoa_don"], row["da_thu"]])
    assert output.getvalue().startswith("Ngày")
    elapsed = perf_counter() - started
    _record("Tổng hợp và xuất báo cáo doanh thu tháng", len(report["daily"]), elapsed, 1.0)
    assert elapsed < 1.0


def test_invoice_and_concurrent_settlement_response(actors, job):
    owner = job["owner"]
    finish(job, actors)
    started = perf_counter()
    invoice = owner.invoice(job["order"], 0, 0)

    def pay_half():
        owner.pay(invoice, 100000, "TIEN_MAT")

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: pay_half(), range(2)))
    elapsed = perf_counter() - started
    assert sum(row["so_tien_thu"] for row in owner.payments(invoice)) == 200000
    _record("Lập hóa đơn và quyết toán đồng thời", 2, elapsed, 2.0)
    assert elapsed < 2.0