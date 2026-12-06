CREATE TABLE lich_hen (
    ma_lich_hen BIGSERIAL PRIMARY KEY,
    bien_so VARCHAR(20),
    ma_khach_hang INT REFERENCES khach_hang(ma_kh),
    ten_khach VARCHAR(100) NOT NULL CHECK (btrim(ten_khach) <> ''),
    so_dien_thoai VARCHAR(20) NOT NULL CHECK (btrim(so_dien_thoai) <> ''),
    ngay_hen DATE NOT NULL,
    gio_hen TIME NOT NULL,
    noi_dung_yeu_cau TEXT NOT NULL CHECK (btrim(noi_dung_yeu_cau) <> ''),
    trang_thai VARCHAR(30) NOT NULL DEFAULT 'cho_xac_nhan'
        CHECK (trang_thai IN ('cho_xac_nhan', 'da_xac_nhan', 'da_tiep_nhan', 'da_huy')),
    ma_ktv_phu_trach INT REFERENCES nhan_vien(ma_nv),
    ngay_tao TIMESTAMP NOT NULL DEFAULT LOCALTIMESTAMP,
    cap_nhat_luc TIMESTAMP NOT NULL DEFAULT LOCALTIMESTAMP,
    ma_psc INT UNIQUE REFERENCES phieu_sua_chua(ma_psc)
);

CREATE INDEX idx_lich_hen_ngay_trang_thai
    ON lich_hen(ngay_hen, trang_thai, gio_hen);

CREATE UNIQUE INDEX uq_lich_hen_ktv_khung_gio
    ON lich_hen(ma_ktv_phu_trach, ngay_hen, gio_hen)
    WHERE ma_ktv_phu_trach IS NOT NULL
      AND trang_thai IN ('cho_xac_nhan', 'da_xac_nhan');