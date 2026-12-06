-- Existing duplicates stay attached to their original history and invoices.
ALTER TABLE chi_tiet_dich_vu ADD COLUMN dong_trung_cu BOOLEAN NOT NULL DEFAULT FALSE;
WITH ranked AS (
    SELECT ma_ctdv,row_number() OVER (PARTITION BY ma_psc,ma_dich_vu ORDER BY ma_ctdv) AS position
    FROM chi_tiet_dich_vu
)
UPDATE chi_tiet_dich_vu c SET dong_trung_cu=TRUE FROM ranked r
WHERE r.ma_ctdv=c.ma_ctdv AND r.position>1;
CREATE UNIQUE INDEX uq_dich_vu_phieu ON chi_tiet_dich_vu(ma_psc,ma_dich_vu) WHERE NOT dong_trung_cu;
CREATE FUNCTION chan_dich_vu_trung() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='UPDATE' AND NEW.ma_psc=OLD.ma_psc AND NEW.ma_dich_vu=OLD.ma_dich_vu THEN
        RETURN NEW;
    END IF;
    PERFORM 1 FROM phieu_sua_chua WHERE ma_psc=NEW.ma_psc FOR UPDATE;
    IF EXISTS (SELECT 1 FROM chi_tiet_dich_vu WHERE ma_psc=NEW.ma_psc AND ma_dich_vu=NEW.ma_dich_vu) THEN
        RAISE EXCEPTION 'Dịch vụ này đã có trong phiếu.' USING ERRCODE='23505',CONSTRAINT='uq_dich_vu_phieu';
    END IF;
    NEW.dong_trung_cu=FALSE;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_chan_dich_vu_trung BEFORE INSERT OR UPDATE OF ma_psc,ma_dich_vu
ON chi_tiet_dich_vu FOR EACH ROW EXECUTE FUNCTION chan_dich_vu_trung();

ALTER TABLE chi_tiet_dich_vu
    ADD COLUMN bat_dau_luc TIMESTAMP,
    ADD COLUMN ket_thuc_luc TIMESTAMP,
    ADD COLUMN gio_dinh_muc NUMERIC(10,2) CHECK (gio_dinh_muc>0),
    ADD COLUMN bao_hanh_thang INT CHECK (bao_hanh_thang BETWEEN 0 AND 120),
    ADD COLUMN bao_hanh_km INT CHECK (bao_hanh_km BETWEEN 0 AND 1000000),
    ADD CHECK (ket_thuc_luc IS NULL OR bat_dau_luc IS NULL OR ket_thuc_luc>=bat_dau_luc);
ALTER TABLE chi_tiet_phu_tung_su_dung
    ADD COLUMN bao_hanh_thang INT CHECK (bao_hanh_thang BETWEEN 0 AND 120),
    ADD COLUMN bao_hanh_km INT CHECK (bao_hanh_km BETWEEN 0 AND 1000000);
ALTER TABLE nghiem_thu
    ADD COLUMN reset_nhac_bao_duong BOOLEAN,
    ADD COLUMN kiem_tra_nuoc_mat_dau_phanh BOOLEAN;
ALTER TABLE giao_xe
    ADD COLUMN chu_ky_nguoi_nhan BYTEA CHECK (octet_length(chu_ky_nguoi_nhan)<=1048576),
    ADD COLUMN ky_bao_duong_thang SMALLINT CHECK (ky_bao_duong_thang IN (3,6)),
    ADD COLUMN bao_duong_tiep_odo BIGINT,
    ADD COLUMN bao_duong_tiep_ngay DATE;
ALTER TABLE phieu_sua_chua ADD COLUMN cap_nhat_hen_luc TIMESTAMP;

CREATE TABLE bang_chung_sua_chua (
    ma_bang_chung SERIAL PRIMARY KEY,
    ma_psc INT NOT NULL REFERENCES phieu_sua_chua(ma_psc),
    ten_tep VARCHAR(255) NOT NULL,
    dinh_dang VARCHAR(32) NOT NULL CHECK (dinh_dang IN ('image/png','image/jpeg','image/webp','video/mp4','video/webm')),
    noi_dung BYTEA NOT NULL CHECK (octet_length(noi_dung) BETWEEN 1 AND 31457280),
    ma_nv INT NOT NULL REFERENCES nhan_vien(ma_nv),
    tao_luc TIMESTAMP NOT NULL DEFAULT LOCALTIMESTAMP
);
CREATE INDEX idx_bang_chung_psc ON bang_chung_sua_chua(ma_psc);

CREATE TABLE yeu_cau_nhap_sua_chua (
    ma_yeu_cau SERIAL PRIMARY KEY,
    ma_psc INT NOT NULL REFERENCES phieu_sua_chua(ma_psc),
    ma_nv INT NOT NULL REFERENCES nhan_vien(ma_nv),
    bat_dau_luc TIMESTAMP NOT NULL DEFAULT LOCALTIMESTAMP,
    hang_ve_du_kien TIMESTAMP NOT NULL,
    ket_thuc_luc TIMESTAMP,
    CHECK (hang_ve_du_kien>bat_dau_luc),
    CHECK (ket_thuc_luc IS NULL OR ket_thuc_luc>=bat_dau_luc)
);
CREATE UNIQUE INDEX uq_yeu_cau_nhap_dang_cho ON yeu_cau_nhap_sua_chua(ma_psc) WHERE ket_thuc_luc IS NULL;
CREATE TABLE chi_tiet_yeu_cau_nhap (
    ma_yeu_cau INT NOT NULL REFERENCES yeu_cau_nhap_sua_chua(ma_yeu_cau),
    ma_phu_tung INT NOT NULL REFERENCES phu_tung(ma_phu_tung),
    so_luong INT NOT NULL CHECK (so_luong>0),
    da_xuat_khi_cho BIGINT NOT NULL CHECK (da_xuat_khi_cho>=0),
    PRIMARY KEY (ma_yeu_cau,ma_phu_tung)
);
CREATE INDEX idx_yeu_cau_phu_tung ON chi_tiet_yeu_cau_nhap(ma_phu_tung,ma_yeu_cau);
CREATE TABLE yeu_cau_nhap_phieu_nhap (
    ma_yeu_cau INT NOT NULL REFERENCES yeu_cau_nhap_sua_chua(ma_yeu_cau),
    ma_phieu_nhap INT NOT NULL REFERENCES phieu_nhap_kho(ma_phieu_nhap),
    PRIMARY KEY (ma_yeu_cau,ma_phieu_nhap)
);

CREATE VIEW v_phu_tung_can_cho AS
SELECT q.ma_yeu_cau,q.ma_psc,d.ma_phu_tung,d.so_luong,p.ten_phu_tung,p.so_luong_ton,
       GREATEST(d.so_luong-GREATEST(COALESCE(x.da_xuat,0)-d.da_xuat_khi_cho,0),0) AS con_can
FROM yeu_cau_nhap_sua_chua q JOIN chi_tiet_yeu_cau_nhap d USING(ma_yeu_cau)
JOIN phu_tung p USING(ma_phu_tung)
LEFT JOIN LATERAL (
    SELECT SUM(so_luong_thuc_dung) AS da_xuat FROM v_phu_tung_thuc_dung x
    WHERE x.ma_psc=q.ma_psc AND x.ma_phu_tung=d.ma_phu_tung
) x ON TRUE;

CREATE VIEW v_hen_giao_hieu_luc AS
SELECT p.ma_psc, p.hen_giao_luc + COALESCE(
    LOCALTIMESTAMP-GREATEST(q.bat_dau_luc,COALESCE(p.cap_nhat_hen_luc,q.bat_dau_luc)), INTERVAL '0') AS hen_hieu_luc
FROM phieu_sua_chua p
LEFT JOIN yeu_cau_nhap_sua_chua q ON q.ma_psc=p.ma_psc AND q.ket_thuc_luc IS NULL;
CREATE OR REPLACE VIEW v_hen_giao AS
SELECT p.ma_psc,
    (h.hen_hieu_luc IS NOT NULL AND h.hen_hieu_luc<LOCALTIMESTAMP
        AND p.trang_thai_sua_chua NOT IN ('DA_HUY','DA_DONG','DA_GIAO_CON_NO')
        AND NOT p.da_giao_theo_phien_ban_cu AND g.ma_psc IS NULL) AS qua_hen
FROM phieu_sua_chua p JOIN v_hen_giao_hieu_luc h USING(ma_psc) LEFT JOIN giao_xe g USING(ma_psc);

CREATE VIEW v_gio_sua_chua AS
SELECT c.ma_ctdv,
    ROUND(EXTRACT(EPOCH FROM (clock.finish-c.bat_dau_luc-COALESCE(
        (SELECT SUM(LEAST(clock.finish,COALESCE(q.ket_thuc_luc,LOCALTIMESTAMP))-
                    GREATEST(c.bat_dau_luc,q.bat_dau_luc))
         FROM yeu_cau_nhap_sua_chua q WHERE q.ma_psc=c.ma_psc
         AND q.bat_dau_luc<clock.finish AND COALESCE(q.ket_thuc_luc,LOCALTIMESTAMP)>c.bat_dau_luc),
         INTERVAL '0')))/3600,2) AS gio_thuc_te
FROM chi_tiet_dich_vu c
CROSS JOIN LATERAL (SELECT COALESCE(c.ket_thuc_luc,LOCALTIMESTAMP) AS finish) clock
WHERE c.bat_dau_luc IS NOT NULL;
