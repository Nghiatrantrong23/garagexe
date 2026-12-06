ALTER TABLE khach_hang ALTER COLUMN so_dien_thoai DROP NOT NULL;
ALTER TABLE khach_hang ADD COLUMN loai_khach VARCHAR(15) NOT NULL DEFAULT 'Cá nhân'
    CHECK (loai_khach IN ('Cá nhân','Doanh nghiệp')),
    ADD COLUMN ma_so_thue VARCHAR(20), ADD COLUMN ten_xuat_hoa_don VARCHAR(150);
ALTER TABLE phieu_tiep_nhan ADD COLUMN ma_kh_tiep_nhan INT REFERENCES khach_hang(ma_kh);
UPDATE phieu_tiep_nhan t SET ma_kh_tiep_nhan=x.ma_kh FROM xe x WHERE x.bien_so=t.bien_so;
ALTER TABLE phieu_tiep_nhan ALTER COLUMN ma_kh_tiep_nhan SET NOT NULL;
CREATE TABLE lich_su_chu_xe (
    id BIGSERIAL PRIMARY KEY, bien_so VARCHAR(20) NOT NULL REFERENCES xe(bien_so) ON UPDATE CASCADE,
    chu_cu INT NOT NULL REFERENCES khach_hang(ma_kh), chu_moi INT NOT NULL REFERENCES khach_hang(ma_kh),
    hieu_luc_luc TIMESTAMP NOT NULL DEFAULT LOCALTIMESTAMP, ma_nv INT NOT NULL REFERENCES nhan_vien(ma_nv)
);
ALTER TABLE xe ADD COLUMN han_dang_kiem DATE, ADD COLUMN han_bao_hiem DATE;
CREATE TABLE lien_he_khach_hang (
    id BIGSERIAL PRIMARY KEY, ma_kh INT NOT NULL REFERENCES khach_hang(ma_kh),
    ho_ten VARCHAR(100) NOT NULL, so_dien_thoai VARCHAR(15), email VARCHAR(100)
);
CREATE TABLE nhat_ky_garage (
    id BIGSERIAL PRIMARY KEY, ma_nv INT NOT NULL REFERENCES nhan_vien(ma_nv),
    thao_tac VARCHAR(50) NOT NULL, tham_chieu TEXT NOT NULL, thoi_diem TIMESTAMP NOT NULL DEFAULT LOCALTIMESTAMP
);
