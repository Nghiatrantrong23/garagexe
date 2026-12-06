ALTER TABLE phieu_tiep_nhan ADD COLUMN nguoi_mang_xe VARCHAR(100),
    ADD COLUMN so_chia_khoa SMALLINT CHECK (so_chia_khoa>=0),
    ADD COLUMN giu_phu_tung_cu BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN hu_hong TEXT[],
    ADD COLUMN chu_ky BYTEA CHECK (octet_length(chu_ky)<=1048576);
CREATE TABLE anh_bien_ban_tiep_nhan (
    id BIGSERIAL PRIMARY KEY, ma_phieu_tn INT NOT NULL REFERENCES phieu_tiep_nhan(ma_phieu_tn),
    ten_tep VARCHAR(255) NOT NULL, mime VARCHAR(32) NOT NULL,
    noi_dung BYTEA NOT NULL CHECK (octet_length(noi_dung) BETWEEN 1 AND 31457280)
);

ALTER TABLE phieu_sua_chua ADD COLUMN hen_giao_goc_luc TIMESTAMP;
UPDATE phieu_sua_chua SET hen_giao_goc_luc=hen_giao_luc
WHERE NOT EXISTS(SELECT 1 FROM yeu_cau_nhap_sua_chua q WHERE q.ma_psc=phieu_sua_chua.ma_psc AND q.ket_thuc_luc IS NOT NULL);
