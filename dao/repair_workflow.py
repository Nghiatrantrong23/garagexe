"""Thao tác kho và bảo dưỡng dùng cùng transaction với phiếu."""


def waiting_info(cur, order_id):
    cur.execute("""SELECT q.*, EXTRACT(EPOCH FROM
        (COALESCE(q.ket_thuc_luc,LOCALTIMESTAMP)-q.bat_dau_luc))/3600 AS gio_cho,
        ARRAY(SELECT ma_phieu_nhap FROM yeu_cau_nhap_phieu_nhap WHERE ma_yeu_cau=q.ma_yeu_cau
              ORDER BY ma_phieu_nhap) AS phieu_nhap
        FROM yeu_cau_nhap_sua_chua q WHERE ma_psc=%s ORDER BY ma_yeu_cau DESC LIMIT 1""", (order_id,))
    request = cur.fetchone()
    if request:
        cur.execute("SELECT * FROM v_phu_tung_can_cho WHERE ma_yeu_cau=%s ORDER BY ten_phu_tung",
                    (request["ma_yeu_cau"],))
        request["parts"] = cur.fetchall()
    return request


def finish_wait(cur, order_id, reason=None):
    cur.execute("""UPDATE phieu_sua_chua p SET hen_giao_luc=h.hen_hieu_luc
        FROM v_hen_giao_hieu_luc h WHERE p.ma_psc=%s AND p.ma_psc=h.ma_psc
          AND EXISTS (SELECT 1 FROM yeu_cau_nhap_sua_chua q WHERE q.ma_psc=p.ma_psc AND q.ket_thuc_luc IS NULL)""",
        (order_id,))
    cur.execute("""UPDATE yeu_cau_nhap_sua_chua SET ket_thuc_luc=LOCALTIMESTAMP,ly_do_huy=%s
        WHERE ma_psc=%s AND ket_thuc_luc IS NULL""", (reason, order_id))


def schedule_maintenance(cur, order_id):
    cur.execute("""UPDATE giao_xe SET bao_duong_tiep_odo=odo_ra::bigint+5000,
        bao_duong_tiep_ngay=(giao_luc+make_interval(months=>ky_bao_duong_thang))::date
        WHERE ma_psc=%s AND ky_bao_duong_thang IS NOT NULL""", (order_id,))
