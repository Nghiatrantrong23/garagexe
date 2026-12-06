-- CT04, CT06, CT07. Older stock has unknown opening cost until verified.
ALTER TABLE phu_tung ADD COLUMN gia_von_binh_quan NUMERIC(14,4) CHECK (gia_von_binh_quan>=0);
ALTER TABLE phu_tung ADD COLUMN moc_gia_von_luc TIMESTAMP;
ALTER TABLE chi_tiet_phu_tung_su_dung ADD COLUMN gia_von_bq_thoi_diem NUMERIC(14,4)
    CHECK (gia_von_bq_thoi_diem>=0);

CREATE TABLE kiem_ke_kho (
    ma_kiem_ke SERIAL PRIMARY KEY,
    ma_phu_tung INT NOT NULL REFERENCES phu_tung(ma_phu_tung),
    ton_truoc INT NOT NULL CHECK (ton_truoc>=0),
    ton_thuc_te INT NOT NULL CHECK (ton_thuc_te>=0),
    chenh_lech INT GENERATED ALWAYS AS (ton_thuc_te-ton_truoc) STORED,
    ly_do TEXT NOT NULL CHECK (btrim(ly_do)<>''),
    ma_nv_duyet INT NOT NULL REFERENCES nhan_vien(ma_nv),
    duyet_luc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    gia_von_xac_nhan NUMERIC(14,4) CHECK (gia_von_xac_nhan>=0)
);
CREATE TABLE bien_dong_kho (
    ma_bien_dong SERIAL PRIMARY KEY,
    ma_phu_tung INT NOT NULL REFERENCES phu_tung(ma_phu_tung),
    loai VARCHAR(12) NOT NULL CHECK (loai IN ('NHAP','XUAT','HOAN_TRA','KIEM_KE')),
    ma_tham_chieu INT NOT NULL,
    ton_truoc INT NOT NULL CHECK (ton_truoc>=0),
    ton_sau INT NOT NULL CHECK (ton_sau>=0),
    ma_nv INT NOT NULL REFERENCES nhan_vien(ma_nv),
    thoi_diem TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_bien_dong_phu_tung ON bien_dong_kho(ma_phu_tung,ma_bien_dong DESC);

CREATE TABLE cau_hinh_hoa_don (
    id BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (id),
    vat_mac_dinh NUMERIC(5,2) NOT NULL CHECK (vat_mac_dinh BETWEEN 0 AND 100),
    nguong_giam_pct NUMERIC(5,2) NOT NULL CHECK (nguong_giam_pct BETWEEN 0 AND 100),
    ma_nv_sua INT REFERENCES nhan_vien(ma_nv),
    sua_luc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
INSERT INTO cau_hinh_hoa_don (vat_mac_dinh,nguong_giam_pct) VALUES (0,100);
CREATE TABLE duyet_giam_gia (
    ma_duyet SERIAL PRIMARY KEY,
    ma_psc INT NOT NULL REFERENCES phieu_sua_chua(ma_psc),
    tien_hang NUMERIC(12,2) NOT NULL CHECK (tien_hang>=0),
    tien_giam NUMERIC(12,2) NOT NULL CHECK (tien_giam>0 AND tien_giam<=tien_hang),
    thue_suat NUMERIC(5,2) NOT NULL CHECK (thue_suat BETWEEN 0 AND 100),
    ly_do TEXT NOT NULL CHECK (btrim(ly_do)<>''),
    ma_nv_yeu_cau INT NOT NULL REFERENCES nhan_vien(ma_nv),
    yeu_cau_luc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    trang_thai VARCHAR(12) NOT NULL DEFAULT 'CHO_DUYET' CHECK (trang_thai IN ('CHO_DUYET','DA_DUYET','THAY_THE')),
    ma_nv_duyet INT REFERENCES nhan_vien(ma_nv),
    duyet_luc TIMESTAMP
);
CREATE UNIQUE INDEX uq_duyet_giam_dang_dung ON duyet_giam_gia(ma_psc) WHERE trang_thai<>'THAY_THE';
ALTER TABLE hoa_don ADD COLUMN ma_duyet_giam INT UNIQUE REFERENCES duyet_giam_gia(ma_duyet);
