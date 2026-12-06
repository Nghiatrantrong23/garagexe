ALTER TABLE cau_hinh_hoa_don ADD COLUMN don_gia_gio_tho NUMERIC(12,2) CHECK (don_gia_gio_tho>=0);

CREATE VIEW v_chi_phi_cong_bao_cao AS
SELECT hd.ma_hoa_don,
    CASE WHEN hd.chi_phi_cong IS NOT NULL THEN hd.chi_phi_cong
         WHEN k.co_gio=k.so_dong THEN ROUND(k.gio*cfg.don_gia_gio_tho,2) END AS chi_phi_cong,
    hd.chi_phi_cong IS NULL AND k.co_gio=k.so_dong AND cfg.don_gia_gio_tho IS NOT NULL AS tam_tinh
FROM hoa_don hd CROSS JOIN cau_hinh_hoa_don cfg
CROSS JOIN LATERAL (
    SELECT COUNT(*) AS so_dong,COUNT(c.gio_dinh_muc) AS co_gio,
           COALESCE(SUM(c.gio_dinh_muc*c.so_luong),0) AS gio
    FROM v_tien_cong_tinh v JOIN chi_tiet_dich_vu c USING(ma_ctdv)
    WHERE v.ma_psc=hd.ma_psc AND v.tien_tinh>0
) k;

CREATE VIEW v_gio_sua_chua_chinh_xac AS
SELECT c.ma_ctdv,
    GREATEST(EXTRACT(EPOCH FROM (clock.finish-c.bat_dau_luc-COALESCE(
        (SELECT SUM(LEAST(clock.finish,COALESCE(q.ket_thuc_luc,LOCALTIMESTAMP))-
                    GREATEST(c.bat_dau_luc,q.bat_dau_luc))
         FROM yeu_cau_nhap_sua_chua q WHERE q.ma_psc=c.ma_psc
           AND q.bat_dau_luc<clock.finish AND COALESCE(q.ket_thuc_luc,LOCALTIMESTAMP)>c.bat_dau_luc),
         INTERVAL '0'))),0)/3600 AS gio_thuc_te
FROM chi_tiet_dich_vu c
CROSS JOIN LATERAL (SELECT COALESCE(c.ket_thuc_luc,LOCALTIMESTAMP) AS finish) clock
WHERE c.bat_dau_luc IS NOT NULL;
