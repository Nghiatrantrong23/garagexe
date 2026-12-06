ALTER TABLE nha_cung_cap
    ADD COLUMN nguoi_lien_he VARCHAR(100),
    ADD COLUMN ma_so_thue VARCHAR(20),
    ADD COLUMN dieu_khoan_thanh_toan VARCHAR(255);

ALTER TABLE phieu_nhap_kho
    ADD COLUMN da_thanh_toan NUMERIC(12,2) CHECK (da_thanh_toan BETWEEN 0 AND tong_tien_nhap),
    ADD COLUMN thanh_toan_luc TIMESTAMP,
    ADD COLUMN ma_nv_thanh_toan INT REFERENCES nhan_vien(ma_nv),
    ADD COLUMN huy_luc TIMESTAMP,
    ADD COLUMN ma_nv_huy INT REFERENCES nhan_vien(ma_nv),
    ADD COLUMN ly_do_huy TEXT;

ALTER TABLE chi_tiet_phieu_nhap
    ADD COLUMN ma_bien_dong_nhap INT REFERENCES bien_dong_kho(ma_bien_dong),
    ADD COLUMN gia_nhap_truoc NUMERIC(12,2),
    ADD COLUMN gia_von_truoc NUMERIC(14,4),
    ADD COLUMN moc_gia_von_truoc TIMESTAMP;
ALTER TABLE bien_dong_kho DROP CONSTRAINT bien_dong_kho_loai_check;
ALTER TABLE bien_dong_kho ADD CHECK (loai IN ('NHAP','XUAT','HOAN_TRA','KIEM_KE','HUY_NHAP'));

ALTER TABLE yeu_cau_nhap_sua_chua
    ADD COLUMN ma_ncc_du_kien INT REFERENCES nha_cung_cap(ma_ncc),
    ADD COLUMN xac_nhan_hang_luc TIMESTAMP,
    ADD COLUMN ma_nv_xac_nhan INT REFERENCES nhan_vien(ma_nv),
    ADD COLUMN ly_do_huy TEXT;

UPDATE phu_tung SET don_vi_tinh='cái' WHERE lower(btrim(don_vi_tinh))='cai';
UPDATE phu_tung SET ten_phu_tung=CASE lower(btrim(ten_phu_tung))
    WHEN 'lop' THEN 'Lốp' WHEN 'vo lang' THEN 'Vô lăng' END
WHERE lower(btrim(ten_phu_tung)) IN ('lop','vo lang');

CREATE INDEX idx_chi_tiet_nhap_phu_tung ON chi_tiet_phieu_nhap(ma_phu_tung,ma_phieu_nhap);

CREATE VIEW v_nha_cung_cap_nhap AS
SELECT c.*, COALESCE(s.tong_nhap,0) AS tong_nhap, COALESCE(s.con_no,0) AS con_no,
    COALESCE(s.chua_doi_chieu,0) AS chua_doi_chieu
FROM nha_cung_cap c LEFT JOIN (
    SELECT ma_ncc,SUM(tong_tien_nhap) AS tong_nhap,SUM(tong_tien_nhap-da_thanh_toan) AS con_no,
        COUNT(*) FILTER (WHERE da_thanh_toan IS NULL) AS chua_doi_chieu
    FROM phieu_nhap_kho WHERE huy_luc IS NULL GROUP BY ma_ncc
) s USING(ma_ncc);
