-- Migration 006: Giai đoạn 2 (P1) - Biên bản tiếp nhận, Từ chối báo giá, Phiên bản báo giá, Checklist nghiệm thu

-- 1. Biên bản tiếp nhận xe: mức nhiên liệu, ngoại thất, tài sản để lại, ảnh lúc nhận
ALTER TABLE phieu_tiep_nhan
    ADD COLUMN IF NOT EXISTS muc_nhien_lieu VARCHAR(20) DEFAULT '1/2',
    ADD COLUMN IF NOT EXISTS tinh_trang_ngoai_that TEXT,
    ADD COLUMN IF NOT EXISTS tai_san_de_lai TEXT,
    ADD COLUMN IF NOT EXISTS anh_tiep_nhan TEXT;

-- 2. Hỗ trợ trạng thái KHACH_TU_CHOI và các trường bổ sung của phiếu sửa chữa
ALTER TABLE phieu_sua_chua DROP CONSTRAINT IF EXISTS phieu_sua_chua_trang_thai_sua_chua_check;
ALTER TABLE phieu_sua_chua ADD CONSTRAINT phieu_sua_chua_trang_thai_sua_chua_check CHECK (
    trang_thai_sua_chua IN (
        'CHO_BAO_GIA', 'CHO_DUYET_BAO_GIA', 'DA_DUYET_BAO_GIA', 'DANG_SUA_CHUA',
        'CHO_PHU_TUNG', 'CHO_DUYET_BO_SUNG', 'HOAN_THANH_KY_THUAT', 'DUNG_SUA_CHUA',
        'CHO_BAN_GIAO', 'DA_GIAO_CON_NO', 'DA_DONG', 'DA_HUY', 'KHACH_TU_CHOI'
    )
);

ALTER TABLE phieu_sua_chua
    ADD COLUMN IF NOT EXISTS ly_do_tu_choi TEXT,
    ADD COLUMN IF NOT EXISTS giam_gia_toan_phieu NUMERIC(12,2) DEFAULT 0,
    ADD COLUMN IF NOT EXISTS ghi_chu_khach TEXT;

-- 3. Chi tiết dịch vụ & phụ tùng báo giá: giảm giá dòng, cờ phát sinh, ghi chú
ALTER TABLE chi_tiet_dich_vu
    ADD COLUMN IF NOT EXISTS giam_gia NUMERIC(12,2) DEFAULT 0,
    ADD COLUMN IF NOT EXISTS la_phat_sinh BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS ghi_chu_hang_muc TEXT;

ALTER TABLE chi_tiet_bao_gia_phu_tung
    ADD COLUMN IF NOT EXISTS giam_gia NUMERIC(12,2) DEFAULT 0,
    ADD COLUMN IF NOT EXISTS la_phat_sinh BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS ghi_chu_hang_muc TEXT;

ALTER TABLE chi_tiet_phu_tung_su_dung
    ADD COLUMN IF NOT EXISTS giam_gia NUMERIC(12,2) DEFAULT 0,
    ADD COLUMN IF NOT EXISTS la_phat_sinh BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS ghi_chu_hang_muc TEXT;

-- 4. Bảng lưu trữ phiên bản báo giá (Quote Versioning)
CREATE TABLE IF NOT EXISTS phien_ban_bao_gia (
    ma_phien_ban SERIAL PRIMARY KEY,
    ma_psc INT NOT NULL REFERENCES phieu_sua_chua(ma_psc) ON DELETE CASCADE,
    so_phien_ban INT NOT NULL,
    tao_luc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ma_nv INT REFERENCES nhan_vien(ma_nv),
    tong_cong NUMERIC(12,2) NOT NULL DEFAULT 0,
    ghi_chu TEXT,
    du_lieu_json JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pbbg_psc ON phien_ban_bao_gia(ma_psc);

-- 5. Checklist nghiệm thu bàn giao chuẩn gara
ALTER TABLE nghiem_thu
    ADD COLUMN IF NOT EXISTS da_chay_thu BOOLEAN DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS da_ve_sinh BOOLEAN DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS da_tra_phu_tung_cu BOOLEAN DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS da_rua_xe BOOLEAN DEFAULT TRUE;

-- 6. Cập nhật view v_hen_giao loại trừ KHACH_TU_CHOI khỏi danh sách quá hạn
CREATE OR REPLACE VIEW v_hen_giao AS
SELECT p.ma_psc,
    (h.hen_hieu_luc IS NOT NULL AND h.hen_hieu_luc<LOCALTIMESTAMP
        AND p.trang_thai_sua_chua NOT IN ('DA_HUY','DA_DONG','DA_GIAO_CON_NO','KHACH_TU_CHOI')
        AND NOT p.da_giao_theo_phien_ban_cu AND g.ma_psc IS NULL) AS qua_hen
FROM phieu_sua_chua p JOIN v_hen_giao_hieu_luc h USING(ma_psc) LEFT JOIN giao_xe g USING(ma_psc);
