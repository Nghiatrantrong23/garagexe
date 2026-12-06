"""Các truy vấn báo cáo chạy trên cùng snapshot, với kỳ tính cả ngày cuối."""
from datetime import date

from models.trang_thai import (TERMINAL_REPAIR_STATES, LoaiBienDongKho as Stock,
                              PhuongThucThanhToan as Payment, TrangThaiCongViec as CV, TrangThaiPhieu as P)


def period_summary(cur, start, end):
    cur.execute("""SELECT COUNT(*) AS invoice_count,COALESCE(SUM(hd.tong_thanh_toan),0) AS invoiced,
        COALESCE(SUM(v.tong_da_thu),0) AS cohort_paid,COALESCE(SUM(v.so_con_no),0) AS cohort_debt,
        COALESCE(ROUND(AVG(hd.tong_thanh_toan),2),0) AS average_invoice,
        COUNT(g.loi_nhuan) AS gross_ready,
        CASE WHEN COUNT(*)>0 AND COUNT(g.loi_nhuan)=COUNT(*) THEN SUM(g.loi_nhuan) END AS gross_profit,
        COUNT(*) FILTER (WHERE g.tam_tinh) AS gross_estimated
        FROM hoa_don hd JOIN v_cong_no_hoa_don v USING(ma_hoa_don)
        JOIN (
            SELECT g.ma_hoa_don,c.tam_tinh,g.doanh_thu_thuan-g.gia_von_phu_tung-c.chi_phi_cong AS loi_nhuan
            FROM v_loi_nhuan_hoa_don g JOIN v_chi_phi_cong_bao_cao c USING(ma_hoa_don)
        ) g USING(ma_hoa_don)
        WHERE hd.ngay_lap_hd >= %s AND hd.ngay_lap_hd < %s::date+1""", (start, end))
    result = dict(cur.fetchone())
    cur.execute("""SELECT
        (SELECT COUNT(*) FROM phieu_tiep_nhan WHERE ngay_tiep_nhan >= %s AND ngay_tiep_nhan < %s::date+1) AS intakes,
        (SELECT COALESCE(SUM(so_tien_thu),0) FROM thanh_toan
         WHERE ngay_thanh_toan >= %s AND ngay_thanh_toan < %s::date+1) AS received""", (start, end, start, end))
    return {**result, **cur.fetchone()}


def load_report(cur, start, end, comparison_period=None):
    cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
    cur.execute("SELECT LOCALTIMESTAMP AS as_of,current_setting('TimeZone') AS zone")
    clock = cur.fetchone()
    period = (start, end)
    current = period_summary(cur, start, end)
    first_day = start.toordinal() - (end - start).days - 1
    previous_period = comparison_period or ((date.fromordinal(first_day), date.fromordinal(start.toordinal() - 1)) if first_day >= 1 else None)
    previous = period_summary(cur, *previous_period) if previous_period else dict.fromkeys(current)
    cur.execute("""SELECT
        (SELECT COUNT(*) FROM phieu_sua_chua WHERE trang_thai_sua_chua NOT IN %s) AS active,
        (SELECT COUNT(*) FROM phieu_sua_chua WHERE trang_thai_sua_chua=%s) AS waiting,
        (SELECT COUNT(*) FROM v_xe_san_sang_giao) AS ready,
        (SELECT COALESCE(SUM(so_con_no),0) FROM v_cong_no_hoa_don) AS debt,
        (SELECT COUNT(*) FROM phu_tung WHERE dang_hoat_dong AND so_luong_ton<muc_ton_toi_thieu) AS low_stock""",
        (TERMINAL_REPAIR_STATES, P.CHO_PHU_TUNG.value))
    summary = {**current, **cur.fetchone()}
    cur.execute("""SELECT ten_phu_tung,don_vi_tinh,so_luong_ton,muc_ton_toi_thieu
        FROM phu_tung WHERE dang_hoat_dong AND so_luong_ton<muc_ton_toi_thieu
        ORDER BY muc_ton_toi_thieu-so_luong_ton DESC,ten_phu_tung""")
    low = cur.fetchall()
    cur.execute("""SELECT ngay,SUM(so_hoa_don) AS so_hoa_don,SUM(tien_hoa_don) AS tien_hoa_don,
        SUM(so_lan_thu) AS so_lan_thu,SUM(da_thu) AS da_thu FROM (
          SELECT ngay_lap_hd::date AS ngay,COUNT(*) AS so_hoa_don,SUM(tong_thanh_toan) AS tien_hoa_don,
            0 AS so_lan_thu,0 AS da_thu FROM hoa_don
          WHERE NOT la_ban_nhap AND ngay_lap_hd >= %s AND ngay_lap_hd < %s::date+1 GROUP BY 1
          UNION ALL
          SELECT ngay_thanh_toan::date,0,0,COUNT(*),SUM(so_tien_thu) FROM thanh_toan
          WHERE ngay_thanh_toan >= %s AND ngay_thanh_toan < %s::date+1 GROUP BY 1
        ) combined GROUP BY ngay ORDER BY ngay DESC""", (*period, *period))
    daily = cur.fetchall()
    cur.execute("""SELECT ngay, SUM(tien_mat) AS tien_mat,SUM(chuyen_khoan) AS chuyen_khoan,
        SUM(the) AS the,SUM(tien_hang) AS tien_hang,SUM(giam) AS giam,SUM(vat) AS vat,
        SUM(chiu_vat) AS taxable,SUM(vat_0) AS no_vat
        FROM (
            SELECT ngay_thanh_toan::date AS ngay,
                COALESCE(SUM(so_tien_thu) FILTER (WHERE phuong_thuc=%s),0) AS tien_mat,
                COALESCE(SUM(so_tien_thu) FILTER (WHERE phuong_thuc=%s),0) AS chuyen_khoan,
                COALESCE(SUM(so_tien_thu) FILTER (WHERE phuong_thuc=%s),0) AS the,
                0 AS tien_hang,0 AS giam,0 AS vat,0 AS chiu_vat,0 AS vat_0 FROM thanh_toan
            WHERE ngay_thanh_toan >= %s AND ngay_thanh_toan < %s::date+1 GROUP BY 1
            UNION ALL SELECT ngay_lap_hd::date,0,0,0,SUM(tong_tien_hang),SUM(tien_giam_gia),SUM(thue_vat),
                COALESCE(SUM(tong_tien_hang-tien_giam_gia) FILTER (WHERE thue_suat>0),0),
                COALESCE(SUM(tong_tien_hang-tien_giam_gia) FILTER (WHERE thue_suat=0),0)
            FROM hoa_don WHERE NOT la_ban_nhap AND ngay_lap_hd >= %s AND ngay_lap_hd < %s::date+1 GROUP BY 1
        ) cash GROUP BY ngay ORDER BY ngay DESC""", (Payment.TIEN_MAT.value,Payment.CHUYEN_KHOAN.value,Payment.THE.value,*period,*period))
    cash = cur.fetchall()
    cur.execute("""SELECT k.ho_ten,t.bien_so,hd.ma_hoa_don,hd.ngay_lap_hd,hd.han_tra,v.so_con_no,
        GREATEST(CURRENT_DATE-hd.ngay_lap_hd::date,0) AS tuoi_no
        FROM v_cong_no_hoa_don v JOIN hoa_don hd USING(ma_hoa_don)
        JOIN phieu_sua_chua p ON p.ma_psc=hd.ma_psc JOIN phieu_tiep_nhan t USING(ma_phieu_tn)
        JOIN khach_hang k ON k.ma_kh=t.ma_kh_tiep_nhan WHERE v.so_con_no>0
        ORDER BY k.ho_ten,hd.ngay_lap_hd""")
    debts = cur.fetchall()
    cur.execute("""SELECT p.ma_phu_tung,p.ten_phu_tung,p.so_luong_ton,c.nhap,c.xuat,c.hoan,c.dieu_chinh,
        c.cuoi_co_bien_dong,COALESCE(c.ton_cuoi-c.nhap+c.xuat-c.hoan-c.dieu_chinh,p.so_luong_ton) AS ton_dau,
        COALESCE(c.ton_cuoi,p.so_luong_ton) AS ton_cuoi,s.doanh_thu,s.lai
        FROM phu_tung p CROSS JOIN LATERAL (
            SELECT COALESCE(SUM(ton_sau-ton_truoc) FILTER (WHERE loai=%(receipt)s AND thoi_diem >= %(start)s AND thoi_diem < %(end)s::date+1),0) AS nhap,
                COALESCE(SUM(ton_truoc-ton_sau) FILTER (WHERE loai=%(issue)s AND thoi_diem >= %(start)s AND thoi_diem < %(end)s::date+1),0) AS xuat,
                COALESCE(SUM(ton_sau-ton_truoc) FILTER (WHERE loai=%(returned)s AND thoi_diem >= %(start)s AND thoi_diem < %(end)s::date+1),0) AS hoan,
                COALESCE(SUM(ton_sau-ton_truoc) FILTER (WHERE loai IN %(adjustment)s AND thoi_diem >= %(start)s AND thoi_diem < %(end)s::date+1),0) AS dieu_chinh,
                MAX(thoi_diem) AS cuoi_co_bien_dong,
                COALESCE((array_agg(ton_sau ORDER BY thoi_diem DESC,ma_bien_dong DESC) FILTER (WHERE thoi_diem<%(end)s::date+1))[1],
                         (array_agg(ton_truoc ORDER BY thoi_diem,ma_bien_dong))[1]) AS ton_cuoi
            FROM bien_dong_kho WHERE ma_phu_tung=p.ma_phu_tung
        ) c CROSS JOIN LATERAL (
            SELECT COALESCE(SUM(v.thanh_tien_thuc),0) AS doanh_thu,
                   CASE WHEN COUNT(*) FILTER (WHERE x.gia_von_bq_thoi_diem IS NULL)=0
                   THEN COALESCE(SUM(v.thanh_tien_thuc-v.so_luong_thuc_dung*x.gia_von_bq_thoi_diem),0) END AS lai
            FROM v_phu_tung_thuc_dung v JOIN chi_tiet_phu_tung_su_dung x USING(ma_ctpt)
            JOIN hoa_don hd ON hd.ma_psc=x.ma_psc
            WHERE x.ma_phu_tung=p.ma_phu_tung AND v.so_luong_thuc_dung>0 AND NOT hd.la_ban_nhap
              AND hd.ngay_lap_hd >= %(start)s AND hd.ngay_lap_hd < %(end)s::date+1
        ) s ORDER BY p.ten_phu_tung""", {"start":start,"end":end,"receipt":Stock.NHAP.value,"issue":Stock.XUAT.value,
                                           "returned":Stock.HOAN_TRA.value,"adjustment":(Stock.KIEM_KE.value,Stock.HUY_NHAP.value)})
    stock = cur.fetchall()
    cur.execute("""SELECT p.ma_psc,t.bien_so,k.ho_ten,t.ngay_tiep_nhan,h.hen_hieu_luc,
        p.trang_thai_sua_chua,late.qua_hen,ready.ma_psc IS NOT NULL AS ready,
        p.trang_thai_sua_chua=%(waiting)s AS waiting,
        p.trang_thai_sua_chua=%(approval)s AND agenda.sent_at < LOCALTIMESTAMP-INTERVAL '24 hours' AS pending_approval,
        p.trang_thai_sua_chua IN %(complete)s AND (hd.ma_hoa_don IS NULL OR hd.la_ban_nhap) AS pending_invoice
        FROM phieu_sua_chua p JOIN phieu_tiep_nhan t USING(ma_phieu_tn) JOIN khach_hang k ON k.ma_kh=t.ma_kh_tiep_nhan
        JOIN v_hen_giao_hieu_luc h USING(ma_psc) JOIN v_hen_giao late USING(ma_psc)
        LEFT JOIN v_xe_san_sang_giao ready USING(ma_psc) LEFT JOIN hoa_don hd USING(ma_psc)
        LEFT JOIN LATERAL (SELECT MAX(ls.thoi_diem) AS sent_at FROM lich_su_trang_thai_phieu ls
                           WHERE ls.ma_psc=p.ma_psc AND ls.trang_thai_moi=%(approval)s) agenda ON TRUE
        WHERE p.trang_thai_sua_chua NOT IN %(terminal)s ORDER BY t.ngay_tiep_nhan""",
        {"waiting":P.CHO_PHU_TUNG.value,"approval":P.CHO_DUYET_BAO_GIA.value,"terminal":TERMINAL_REPAIR_STATES,
         "complete":(P.HOAN_THANH_KY_THUAT.value,P.DUNG_SUA_CHUA.value)})
    workshop = cur.fetchall()
    cur.execute("""SELECT COUNT(*) FILTER (WHERE result=%(refused)s) AS refusals,COUNT(result) AS decisions,
        ROUND(AVG(EXTRACT(EPOCH FROM (decided-sent))/3600),2) AS decision_hours,
        ROUND(AVG(EXTRACT(EPOCH FROM (delivered-intake))/3600),2) AS workshop_hours
        FROM (
            SELECT t.ngay_tiep_nhan AS intake,g.giao_luc AS delivered,s.sent,d.result,d.decided
            FROM phieu_tiep_nhan t JOIN phieu_sua_chua p USING(ma_phieu_tn) LEFT JOIN giao_xe g USING(ma_psc)
            LEFT JOIN LATERAL (SELECT MIN(thoi_diem) AS sent FROM lich_su_trang_thai_phieu
                WHERE ma_psc=p.ma_psc AND trang_thai_moi=%(sent)s) s ON TRUE
            LEFT JOIN LATERAL (SELECT trang_thai_moi AS result,thoi_diem AS decided FROM lich_su_trang_thai_phieu
                WHERE ma_psc=p.ma_psc AND thoi_diem>=s.sent AND trang_thai_moi IN %(outcomes)s
                ORDER BY thoi_diem,ma_ls LIMIT 1) d ON TRUE
            WHERE t.ngay_tiep_nhan >= %(start)s AND t.ngay_tiep_nhan < %(end)s::date+1
        ) lifecycle""", {"start":start,"end":end,"refused":P.KHACH_TU_CHOI.value,"sent":P.CHO_DUYET_BAO_GIA.value,
                           "outcomes":(P.DA_DUYET_BAO_GIA.value,P.KHACH_TU_CHOI.value)})
    lifecycle = cur.fetchone()
    cur.execute("""SELECT d.ten_dich_vu,COUNT(*) AS so_dong,COUNT(DISTINCT c.ma_psc) AS so_phieu,
        SUM(c.tien_tinh) AS tien_cong FROM v_tien_cong_tinh c JOIN dich_vu d USING(ma_dich_vu)
        JOIN hoa_don hd USING(ma_psc) WHERE NOT hd.la_ban_nhap AND hd.ngay_lap_hd >= %s
        AND hd.ngay_lap_hd < %s::date+1 AND c.tien_tinh>0
        GROUP BY d.ma_dich_vu,d.ten_dich_vu ORDER BY tien_cong DESC,d.ten_dich_vu""", period)
    services = cur.fetchall()
    cur.execute("""SELECT COALESCE(nv.ho_ten,'Chưa phân công') AS ky_thuat_vien,
        COUNT(*) AS so_dong,COUNT(DISTINCT c.ma_psc) AS so_phieu,SUM(c.tien_tinh) AS tien_cong
        FROM v_tien_cong_tinh c JOIN hoa_don hd USING(ma_psc)
        LEFT JOIN nhan_vien nv ON nv.ma_nv=c.ma_ktv_thuc_hien
        WHERE NOT hd.la_ban_nhap AND hd.ngay_lap_hd >= %s AND hd.ngay_lap_hd < %s::date+1
        AND c.tien_tinh>0 GROUP BY nv.ma_nv,nv.ho_ten ORDER BY tien_cong DESC,ky_thuat_vien""", period)
    technicians = cur.fetchall()
    cur.execute("""SELECT p.ma_psc,tn.bien_so,k.ho_ten,k.so_dien_thoai,p.hen_giao_goc_luc AS hen_goc,
        h.hen_hieu_luc AS hen_giao_luc,p.muc_uu_tien,p.trang_thai_sua_chua,
        EXTRACT(EPOCH FROM (LOCALTIMESTAMP-h.hen_hieu_luc))::bigint AS tre_giay,
        staff.ktv,
        CASE WHEN p.trang_thai_sua_chua=%s THEN 'Chờ phụ tùng'
             WHEN p.trang_thai_sua_chua=%s THEN 'Chờ khách duyệt'
             WHEN p.trang_thai_sua_chua=%s OR debt.ma_psc IS NOT NULL THEN 'Chờ bàn giao'
             WHEN p.trang_thai_sua_chua IN %s AND hd.ma_hoa_don IS NULL THEN 'Chưa lập hóa đơn'
             WHEN hd.la_ban_nhap THEN 'Chưa chốt hóa đơn'
             WHEN no.so_con_no>0 THEN 'Chờ thu tiền hoặc duyệt giao nợ'
             ELSE 'Chưa hoàn tất sửa chữa' END AS ly_do
        FROM phieu_sua_chua p JOIN v_hen_giao hg USING(ma_psc)
        JOIN v_hen_giao_hieu_luc h USING(ma_psc)
        JOIN phieu_tiep_nhan tn USING(ma_phieu_tn) JOIN khach_hang k ON k.ma_kh=tn.ma_kh_tiep_nhan
        LEFT JOIN hoa_don hd USING(ma_psc) LEFT JOIN v_cong_no_hoa_don no USING(ma_hoa_don)
        LEFT JOIN duyet_giao_no debt ON debt.ma_psc=p.ma_psc
        LEFT JOIN LATERAL (SELECT string_agg(DISTINCT nv.ho_ten,', ' ORDER BY nv.ho_ten) AS ktv
            FROM chi_tiet_dich_vu cd JOIN nhan_vien nv ON nv.ma_nv=cd.ma_ktv_thuc_hien WHERE cd.ma_psc=p.ma_psc) staff ON TRUE
        WHERE hg.qua_hen ORDER BY p.muc_uu_tien DESC,h.hen_hieu_luc""",
        (P.CHO_PHU_TUNG.value,P.CHO_DUYET_BAO_GIA.value,P.CHO_BAN_GIAO.value,(P.HOAN_THANH_KY_THUAT.value,P.DUNG_SUA_CHUA.value)))
    overdue = cur.fetchall()
    cur.execute("""SELECT tn.ma_phieu_tn,p.ma_psc,tn.ngay_tiep_nhan,tn.bien_so,k.ho_ten,
        tn.so_odo,p.trang_thai_sua_chua FROM phieu_tiep_nhan tn
        LEFT JOIN phieu_sua_chua p USING(ma_phieu_tn) JOIN khach_hang k ON k.ma_kh=tn.ma_kh_tiep_nhan
        WHERE tn.ngay_tiep_nhan >= %s AND tn.ngay_tiep_nhan < %s::date+1
        ORDER BY tn.ngay_tiep_nhan DESC,tn.ma_phieu_tn DESC""", period)
    intakes = cur.fetchall()
    cur.execute("""SELECT g.*,tn.bien_so,c.chi_phi_cong AS chi_phi_hieu_luc,c.tam_tinh,
        g.doanh_thu_thuan-g.gia_von_phu_tung-c.chi_phi_cong AS loi_nhuan_hieu_luc
        FROM v_loi_nhuan_hoa_don g JOIN v_chi_phi_cong_bao_cao c USING(ma_hoa_don)
        JOIN phieu_sua_chua p USING(ma_psc) JOIN phieu_tiep_nhan tn USING(ma_phieu_tn)
        WHERE EXISTS (SELECT 1 FROM v_cong_no_hoa_don v WHERE v.ma_hoa_don=g.ma_hoa_don)
        AND g.ngay_lap_hd >= %s AND g.ngay_lap_hd < %s::date+1
        ORDER BY g.ngay_lap_hd DESC,g.ma_hoa_don DESC""", period)
    margins = [{**r, "chi_phi_cong": r["chi_phi_hieu_luc"], "loi_nhuan": r["loi_nhuan_hieu_luc"]} for r in cur.fetchall()]
    cur.execute("""SELECT n.ho_ten AS ky_thuat_vien,COUNT(*) AS so_viec,
        COUNT(*) FILTER (WHERE c.gio_dinh_muc IS NOT NULL) AS co_dinh_muc,
        SUM(g.gio_thuc_te) AS gio_thuc_te,
        SUM(g.gio_thuc_te) FILTER (WHERE c.gio_dinh_muc IS NOT NULL) AS gio_so_sanh,
        SUM(c.gio_dinh_muc*c.so_luong) AS gio_dinh_muc
        FROM chi_tiet_dich_vu c JOIN v_gio_sua_chua_chinh_xac g USING(ma_ctdv)
        JOIN nhan_vien n ON n.ma_nv=c.ma_ktv_thuc_hien
        WHERE c.trang_thai_cong_viec=%s
          AND c.ket_thuc_luc >= %s AND c.ket_thuc_luc < %s::date+1
        GROUP BY n.ma_nv,n.ho_ten ORDER BY n.ho_ten""", (CV.HOAN_THANH.value,*period))
    performance = cur.fetchall()
    return {"summary": summary, "previous": previous, "previous_period": previous_period, "clock": clock,
            "low": low, "daily": daily, "services": services, "technicians": technicians, "overdue": overdue,
            "intakes": intakes, "margins": margins, "performance": performance,
            "debts": debts, "stock": stock, "cash": cash, "workshop": workshop, "lifecycle": lifecycle}
