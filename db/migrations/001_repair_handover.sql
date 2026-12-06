-- CT01, CT02, CT03, CT05. Preserve the historical state of existing orders.
ALTER TABLE phieu_sua_chua ADD COLUMN da_giao_theo_phien_ban_cu BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE phieu_sua_chua ADD COLUMN dong_theo_phien_ban_cu BOOLEAN NOT NULL DEFAULT FALSE;
UPDATE phieu_sua_chua SET da_giao_theo_phien_ban_cu=TRUE WHERE trang_thai_sua_chua='DA_GIAO_CON_NO';
UPDATE phieu_sua_chua SET dong_theo_phien_ban_cu=TRUE WHERE trang_thai_sua_chua='DA_DONG';
ALTER TABLE phieu_sua_chua DROP CONSTRAINT phieu_sua_chua_trang_thai_sua_chua_check;
ALTER TABLE phieu_sua_chua ADD CHECK (trang_thai_sua_chua IN (
    'CHO_BAO_GIA', 'CHO_DUYET_BAO_GIA', 'DA_DUYET_BAO_GIA', 'DANG_SUA_CHUA',
    'CHO_PHU_TUNG', 'CHO_DUYET_BO_SUNG', 'HOAN_THANH_KY_THUAT', 'DUNG_SUA_CHUA',
    'CHO_BAN_GIAO', 'DA_GIAO_CON_NO', 'DA_DONG', 'DA_HUY'));

CREATE TABLE giao_xe (
    ma_psc INT PRIMARY KEY REFERENCES phieu_sua_chua(ma_psc),
    nguoi_nhan VARCHAR(100) NOT NULL CHECK (btrim(nguoi_nhan)<>''),
    ma_nv_giao INT NOT NULL REFERENCES nhan_vien(ma_nv),
    giao_luc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    odo_ra INT NOT NULL CHECK (odo_ra>=0)
);
CREATE TABLE duyet_giao_no (
    ma_psc INT PRIMARY KEY REFERENCES phieu_sua_chua(ma_psc),
    ma_nv_duyet INT NOT NULL REFERENCES nhan_vien(ma_nv),
    duyet_luc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ly_do TEXT NOT NULL CHECK (btrim(ly_do)<>'')
);
CREATE TABLE nghiem_thu (
    ma_psc INT PRIMARY KEY REFERENCES phieu_sua_chua(ma_psc),
    ma_nv INT NOT NULL REFERENCES nhan_vien(ma_nv),
    nghiem_thu_luc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    kiem_tra_cong_viec BOOLEAN NOT NULL CHECK (kiem_tra_cong_viec),
    kiem_tra_vat_tu BOOLEAN NOT NULL CHECK (kiem_tra_vat_tu),
    kiem_tra_an_toan BOOLEAN NOT NULL CHECK (kiem_tra_an_toan),
    kiem_tra_van_hanh BOOLEAN NOT NULL CHECK (kiem_tra_van_hanh),
    ghi_chu TEXT,
    ly_do_tu_nghiem_thu TEXT
);
CREATE TABLE dung_sua_chua (
    ma_psc INT PRIMARY KEY REFERENCES phieu_sua_chua(ma_psc),
    ma_nv INT NOT NULL REFERENCES nhan_vien(ma_nv),
    dung_luc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ly_do TEXT NOT NULL CHECK (btrim(ly_do)<>'')
);
CREATE TABLE dung_sua_tien_cong (
    ma_psc INT NOT NULL REFERENCES dung_sua_chua(ma_psc),
    ma_ctdv INT NOT NULL REFERENCES chi_tiet_dich_vu(ma_ctdv),
    tien_chot NUMERIC(12,2) NOT NULL CHECK (tien_chot>=0),
    PRIMARY KEY (ma_psc,ma_ctdv)
);
CREATE TABLE dung_sua_vat_tu (
    ma_psc INT NOT NULL REFERENCES dung_sua_chua(ma_psc),
    ma_ctpt INT NOT NULL REFERENCES chi_tiet_phu_tung_su_dung(ma_ctpt),
    da_xuat INT NOT NULL CHECK (da_xuat>0),
    da_tra_truoc INT NOT NULL CHECK (da_tra_truoc>=0),
    tra_them INT NOT NULL CHECK (tra_them>=0),
    thuc_dung INT NOT NULL CHECK (thuc_dung=da_xuat-da_tra_truoc-tra_them AND thuc_dung>=0),
    PRIMARY KEY (ma_psc,ma_ctpt)
);
ALTER TABLE hoa_don ADD COLUMN han_tra DATE;
CREATE INDEX idx_hd_han_tra ON hoa_don(han_tra) WHERE han_tra IS NOT NULL;

CREATE VIEW v_tien_cong_tinh AS
SELECT c.ma_psc, c.ma_ctdv, c.ma_dich_vu, c.ma_ktv_thuc_hien,
    CASE WHEN ds.ma_psc IS NULL THEN c.thanh_tien ELSE COALESCE(tc.tien_chot,0) END AS tien_tinh
FROM chi_tiet_dich_vu c
LEFT JOIN dung_sua_chua ds ON ds.ma_psc=c.ma_psc
LEFT JOIN dung_sua_tien_cong tc ON tc.ma_psc=c.ma_psc AND tc.ma_ctdv=c.ma_ctdv
WHERE c.da_duyet;
