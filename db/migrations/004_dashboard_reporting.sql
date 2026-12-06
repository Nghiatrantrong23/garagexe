ALTER TABLE hoa_don ADD COLUMN chi_phi_cong NUMERIC(12,2) CHECK (chi_phi_cong>=0);
ALTER TABLE hoa_don ADD COLUMN ma_nv_ghi_chi_phi_cong INT REFERENCES nhan_vien(ma_nv);
ALTER TABLE hoa_don ADD COLUMN ghi_chi_phi_luc TIMESTAMP;
ALTER TABLE hoa_don ADD COLUMN ghi_chu_chi_phi_cong TEXT;

CREATE VIEW v_xe_san_sang_giao AS
SELECT p.ma_psc
FROM phieu_sua_chua p
JOIN hoa_don hd USING(ma_psc)
LEFT JOIN duyet_giao_no d USING(ma_psc)
LEFT JOIN giao_xe g USING(ma_psc)
WHERE g.ma_psc IS NULL AND NOT p.da_giao_theo_phien_ban_cu AND (
    p.trang_thai_sua_chua='CHO_BAN_GIAO'
    OR (p.trang_thai_sua_chua IN ('HOAN_THANH_KY_THUAT','DUNG_SUA_CHUA') AND d.ma_psc IS NOT NULL)
);

CREATE VIEW v_loi_nhuan_hoa_don AS
SELECT hd.ma_hoa_don,hd.ma_psc,hd.ngay_lap_hd,hd.tong_tien_hang-hd.tien_giam_gia AS doanh_thu_thuan,
    CASE WHEN cost.thieu_gia_von=0 THEN cost.gia_von END AS gia_von_phu_tung,
    hd.chi_phi_cong,hd.ghi_chu_chi_phi_cong,n.ho_ten AS nguoi_ghi_chi_phi,hd.ghi_chi_phi_luc,
    CASE WHEN cost.thieu_gia_von=0 AND hd.chi_phi_cong IS NOT NULL
        THEN hd.tong_tien_hang-hd.tien_giam_gia-cost.gia_von-hd.chi_phi_cong END AS loi_nhuan
FROM hoa_don hd
LEFT JOIN nhan_vien n ON n.ma_nv=hd.ma_nv_ghi_chi_phi_cong
CROSS JOIN LATERAL (
    SELECT COUNT(*) FILTER (WHERE x.gia_von_bq_thoi_diem IS NULL) AS thieu_gia_von,
           ROUND(COALESCE(SUM(v.so_luong_thuc_dung*x.gia_von_bq_thoi_diem),0),2) AS gia_von
    FROM v_phu_tung_thuc_dung v JOIN chi_tiet_phu_tung_su_dung x USING(ma_ctpt)
    WHERE v.ma_psc=hd.ma_psc AND v.so_luong_thuc_dung>0
) cost;
