-- ============================================================
-- SCHEMA POSTGRESQL - HỆ THỐNG QUẢN LÝ GARAGE XE
-- Khớp với ERD (garage_erd.puml), SM-01, SM-02
-- Chạy: psql -U postgres -d garage -f schema.sql
-- ============================================================

BEGIN;

-- ------------------------------------------------------------
-- 1. Tài khoản và nhân viên
-- ------------------------------------------------------------
CREATE TABLE vai_tro (
    ma_vai_tro   SERIAL PRIMARY KEY,
    ten_vai_tro  VARCHAR(50) NOT NULL UNIQUE,
    mo_ta        TEXT
);

CREATE TABLE nhan_vien (
    ma_nv                SERIAL PRIMARY KEY,
    ho_ten               VARCHAR(100) NOT NULL,
    so_dien_thoai        VARCHAR(15)  NOT NULL UNIQUE,
    email                VARCHAR(100),
    trang_thai_lam_viec  BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE tai_khoan (
    ma_tk            SERIAL PRIMARY KEY,
    ma_nv            INT NOT NULL UNIQUE REFERENCES nhan_vien(ma_nv),
    ma_vai_tro       INT NOT NULL REFERENCES vai_tro(ma_vai_tro),
    ten_dang_nhap    VARCHAR(50)  NOT NULL UNIQUE,
    mat_khau_hash    VARCHAR(255) NOT NULL,
    trang_thai_khoa  BOOLEAN NOT NULL DEFAULT FALSE
);

-- ------------------------------------------------------------
-- 2. Khách hàng, xe, tiếp nhận
-- ------------------------------------------------------------
CREATE TABLE khach_hang (
    ma_kh          SERIAL PRIMARY KEY,
    ho_ten         VARCHAR(100) NOT NULL,
    so_dien_thoai  VARCHAR(15)  NOT NULL UNIQUE,
    dia_chi        VARCHAR(255),
    email          VARCHAR(100)
);

CREATE TABLE hang_xe (
    ma_hang_xe      SERIAL PRIMARY KEY,
    ten_hang_xe     VARCHAR(50) NOT NULL UNIQUE,
    xuat_xu         VARCHAR(50),
    dang_hoat_dong  BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE xe (
    bien_so       VARCHAR(20) PRIMARY KEY,
    ma_kh         INT NOT NULL REFERENCES khach_hang(ma_kh),
    ma_hang_xe    INT NOT NULL REFERENCES hang_xe(ma_hang_xe),
    doi_xe        VARCHAR(100),
    nam_san_xuat  INT CHECK (nam_san_xuat IS NULL OR nam_san_xuat BETWEEN 1900 AND 2100),
    mau_sac       VARCHAR(30),
    so_khung      VARCHAR(50),
    so_may        VARCHAR(50)
);

CREATE TABLE phieu_tiep_nhan (
    ma_phieu_tn         SERIAL PRIMARY KEY,
    bien_so             VARCHAR(20) NOT NULL REFERENCES xe(bien_so) ON UPDATE CASCADE,
    ma_nv_tiep_nhan     INT NOT NULL REFERENCES nhan_vien(ma_nv),
    ngay_tiep_nhan      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    so_odo              INT NOT NULL CHECK (so_odo >= 0),
    tinh_trang_ban_dau  TEXT NOT NULL,
    trang_thai_tn       VARCHAR(30) NOT NULL DEFAULT 'DANG_XU_LY'
        CHECK (trang_thai_tn IN ('DANG_XU_LY', 'DA_DONG'))
);

-- Mỗi biển số chỉ có một phiếu tiếp nhận đang mở (chặn cả race condition)
CREATE UNIQUE INDEX uq_phieu_tn_dang_mo
    ON phieu_tiep_nhan (bien_so)
    WHERE trang_thai_tn <> 'DA_DONG';

-- ------------------------------------------------------------
-- 3. Phiếu sửa chữa
-- ------------------------------------------------------------
CREATE TABLE phieu_sua_chua (
    ma_psc                   SERIAL PRIMARY KEY,
    ma_phieu_tn              INT NOT NULL UNIQUE REFERENCES phieu_tiep_nhan(ma_phieu_tn),
    ngay_lap                 TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ngay_hoan_thanh_du_kien  TIMESTAMP,
    ngay_hoan_thanh_thuc_te  TIMESTAMP,
    chan_doan_ky_thuat       TEXT,
    ly_do_huy                TEXT,
    trang_thai_sua_chua      VARCHAR(30) NOT NULL DEFAULT 'CHO_BAO_GIA'
        CHECK (trang_thai_sua_chua IN (
            'CHO_BAO_GIA', 'CHO_DUYET_BAO_GIA', 'DA_DUYET_BAO_GIA',
            'DANG_SUA_CHUA', 'CHO_PHU_TUNG', 'CHO_DUYET_BO_SUNG',
            'HOAN_THANH_KY_THUAT', 'DA_GIAO_CON_NO', 'DA_DONG', 'DA_HUY')),
    tong_tien_dich_vu        NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (tong_tien_dich_vu >= 0),
    tong_tien_phu_tung       NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (tong_tien_phu_tung >= 0)
);

CREATE TABLE lich_su_trang_thai_phieu (
    ma_ls            SERIAL PRIMARY KEY,
    ma_psc           INT NOT NULL REFERENCES phieu_sua_chua(ma_psc),
    ma_nv            INT NOT NULL REFERENCES nhan_vien(ma_nv),
    trang_thai_cu    VARCHAR(30),
    trang_thai_moi   VARCHAR(30) NOT NULL,
    thoi_diem        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ghi_chu          TEXT
);

CREATE TABLE dich_vu (
    ma_dich_vu             SERIAL PRIMARY KEY,
    ten_dich_vu            VARCHAR(150) NOT NULL,
    don_gia_cong_hien_tai  NUMERIC(12,2) NOT NULL CHECK (don_gia_cong_hien_tai >= 0),
    thoi_gian_dinh_muc_gio NUMERIC(4,1) CHECK (thoi_gian_dinh_muc_gio IS NULL OR thoi_gian_dinh_muc_gio > 0),
    dang_hoat_dong         BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE chi_tiet_dich_vu (
    ma_ctdv                 SERIAL PRIMARY KEY,
    ma_psc                  INT NOT NULL REFERENCES phieu_sua_chua(ma_psc),
    ma_dich_vu              INT NOT NULL REFERENCES dich_vu(ma_dich_vu),
    ma_ktv_thuc_hien        INT REFERENCES nhan_vien(ma_nv),
    loai_hang_muc           VARCHAR(20) NOT NULL DEFAULT 'BAO_GIA'
        CHECK (loai_hang_muc IN ('BAO_GIA', 'BO_SUNG')),
    da_duyet                BOOLEAN NOT NULL DEFAULT FALSE,
    so_luong                INT NOT NULL CHECK (so_luong > 0),
    don_gia_cong_thoi_diem  NUMERIC(12,2) NOT NULL CHECK (don_gia_cong_thoi_diem >= 0),
    thanh_tien              NUMERIC(12,2) NOT NULL,
    trang_thai_cong_viec    VARCHAR(30) NOT NULL DEFAULT 'CHO_THUC_HIEN'
        CHECK (trang_thai_cong_viec IN ('CHO_THUC_HIEN', 'DANG_THUC_HIEN', 'HOAN_THANH')),
    CONSTRAINT ck_ctdv_thanh_tien CHECK (thanh_tien = so_luong * don_gia_cong_thoi_diem)
);

-- ------------------------------------------------------------
-- 4. Kho phụ tùng
-- ------------------------------------------------------------
CREATE TABLE nha_cung_cap (
    ma_ncc          SERIAL PRIMARY KEY,
    ten_ncc         VARCHAR(150) NOT NULL,
    so_dien_thoai   VARCHAR(15)  NOT NULL,
    dia_chi         VARCHAR(255),
    dang_hoat_dong  BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE phu_tung (
    ma_phu_tung            SERIAL PRIMARY KEY,
    ten_phu_tung           VARCHAR(150) NOT NULL,
    don_vi_tinh            VARCHAR(30)  NOT NULL,
    so_luong_ton           INT NOT NULL DEFAULT 0 CHECK (so_luong_ton >= 0),
    muc_ton_toi_thieu      INT NOT NULL DEFAULT 0 CHECK (muc_ton_toi_thieu >= 0),
    don_gia_nhap_gan_nhat  NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (don_gia_nhap_gan_nhat >= 0),
    don_gia_ban_hien_tai   NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (don_gia_ban_hien_tai >= 0),
    dang_hoat_dong         BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE chi_tiet_bao_gia_phu_tung (
    ma_ctbg              SERIAL PRIMARY KEY,
    ma_psc               INT NOT NULL REFERENCES phieu_sua_chua(ma_psc),
    ma_phu_tung          INT NOT NULL REFERENCES phu_tung(ma_phu_tung),
    loai_hang_muc        VARCHAR(20) NOT NULL DEFAULT 'BAO_GIA'
        CHECK (loai_hang_muc IN ('BAO_GIA', 'BO_SUNG')),
    da_duyet             BOOLEAN NOT NULL DEFAULT FALSE,
    so_luong_du_kien     INT NOT NULL CHECK (so_luong_du_kien > 0),
    don_gia_ban_du_kien  NUMERIC(12,2) NOT NULL CHECK (don_gia_ban_du_kien >= 0),
    thanh_tien_du_kien   NUMERIC(12,2) NOT NULL,
    CONSTRAINT ck_ctbg_thanh_tien CHECK (thanh_tien_du_kien = so_luong_du_kien * don_gia_ban_du_kien)
);

CREATE TABLE chi_tiet_phu_tung_su_dung (
    ma_ctpt                SERIAL PRIMARY KEY,
    ma_psc                 INT NOT NULL REFERENCES phieu_sua_chua(ma_psc),
    ma_phu_tung            INT NOT NULL REFERENCES phu_tung(ma_phu_tung),
    ma_nv_kho              INT NOT NULL REFERENCES nhan_vien(ma_nv),
    ngay_xuat              TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    so_luong_xuat          INT NOT NULL CHECK (so_luong_xuat > 0),
    don_gia_ban_thoi_diem  NUMERIC(12,2) NOT NULL CHECK (don_gia_ban_thoi_diem >= 0),
    don_gia_von_thoi_diem  NUMERIC(12,2) NOT NULL CHECK (don_gia_von_thoi_diem >= 0),
    thanh_tien             NUMERIC(12,2) NOT NULL,
    CONSTRAINT ck_ctpt_thanh_tien CHECK (thanh_tien = so_luong_xuat * don_gia_ban_thoi_diem)
);

CREATE TABLE hoan_tra_phu_tung (
    ma_hoan_tra  SERIAL PRIMARY KEY,
    ma_ctpt      INT NOT NULL REFERENCES chi_tiet_phu_tung_su_dung(ma_ctpt),
    ma_nv_kho    INT NOT NULL REFERENCES nhan_vien(ma_nv),
    ngay_tra     TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    so_luong_tra INT NOT NULL CHECK (so_luong_tra > 0),
    ly_do        TEXT
);

CREATE TABLE phieu_nhap_kho (
    ma_phieu_nhap  SERIAL PRIMARY KEY,
    ma_ncc         INT NOT NULL REFERENCES nha_cung_cap(ma_ncc),
    ma_nv_kho      INT NOT NULL REFERENCES nhan_vien(ma_nv),
    ngay_nhap      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    tong_tien_nhap NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (tong_tien_nhap >= 0),
    ghi_chu        TEXT
);

CREATE TABLE chi_tiet_phieu_nhap (
    ma_ctpn        SERIAL PRIMARY KEY,
    ma_phieu_nhap  INT NOT NULL REFERENCES phieu_nhap_kho(ma_phieu_nhap),
    ma_phu_tung    INT NOT NULL REFERENCES phu_tung(ma_phu_tung),
    so_luong_nhap  INT NOT NULL CHECK (so_luong_nhap > 0),
    don_gia_nhap   NUMERIC(12,2) NOT NULL CHECK (don_gia_nhap >= 0),
    thanh_tien     NUMERIC(12,2) NOT NULL,
    CONSTRAINT ck_ctpn_thanh_tien CHECK (thanh_tien = so_luong_nhap * don_gia_nhap)
);

-- ------------------------------------------------------------
-- 5. Hóa đơn và thanh toán
-- ------------------------------------------------------------
CREATE TABLE hoa_don (
    ma_hoa_don             SERIAL PRIMARY KEY,
    ma_psc                 INT NOT NULL UNIQUE REFERENCES phieu_sua_chua(ma_psc),
    ma_nv_lap              INT NOT NULL REFERENCES nhan_vien(ma_nv),
    ngay_lap_hd            TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    tong_tien_hang         NUMERIC(12,2) NOT NULL CHECK (tong_tien_hang >= 0),
    tien_giam_gia          NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (tien_giam_gia >= 0),
    thue_suat              NUMERIC(5,2)  NOT NULL DEFAULT 0 CHECK (thue_suat BETWEEN 0 AND 100),
    thue_vat               NUMERIC(12,2) NOT NULL DEFAULT 0 CHECK (thue_vat >= 0),
    tong_thanh_toan        NUMERIC(12,2) NOT NULL CHECK (tong_thanh_toan >= 0),
    trang_thai_thanh_toan  VARCHAR(30) NOT NULL DEFAULT 'CHUA_THANH_TOAN'
        CHECK (trang_thai_thanh_toan IN ('CHUA_THANH_TOAN', 'THANH_TOAN_MOT_PHAN', 'DA_THANH_TOAN')),
    CONSTRAINT ck_hd_giam_gia CHECK (tien_giam_gia <= tong_tien_hang)
);

CREATE TABLE thanh_toan (
    ma_thanh_toan    SERIAL PRIMARY KEY,
    ma_hoa_don       INT NOT NULL REFERENCES hoa_don(ma_hoa_don),
    ma_nv_thu        INT NOT NULL REFERENCES nhan_vien(ma_nv),
    ngay_thanh_toan  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    so_tien_thu      NUMERIC(12,2) NOT NULL CHECK (so_tien_thu > 0),
    phuong_thuc      VARCHAR(50) NOT NULL
        CHECK (phuong_thuc IN ('TIEN_MAT', 'CHUYEN_KHOAN', 'THE')),
    ghi_chu          TEXT
);

-- ------------------------------------------------------------
-- 6. Index cho khóa ngoại và cột hay lọc
-- ------------------------------------------------------------
CREATE INDEX idx_xe_ma_kh              ON xe(ma_kh);
CREATE INDEX idx_ptn_bien_so           ON phieu_tiep_nhan(bien_so);
CREATE INDEX idx_psc_trang_thai        ON phieu_sua_chua(trang_thai_sua_chua);
CREATE INDEX idx_lstt_psc              ON lich_su_trang_thai_phieu(ma_psc);
CREATE INDEX idx_ctdv_psc              ON chi_tiet_dich_vu(ma_psc);
CREATE INDEX idx_ctdv_ktv              ON chi_tiet_dich_vu(ma_ktv_thuc_hien);
CREATE INDEX idx_ctbg_psc              ON chi_tiet_bao_gia_phu_tung(ma_psc);
CREATE INDEX idx_ctpt_psc              ON chi_tiet_phu_tung_su_dung(ma_psc);
CREATE INDEX idx_ctpt_phu_tung         ON chi_tiet_phu_tung_su_dung(ma_phu_tung);
CREATE INDEX idx_htpt_ctpt             ON hoan_tra_phu_tung(ma_ctpt);
CREATE INDEX idx_pnk_ncc               ON phieu_nhap_kho(ma_ncc);
CREATE INDEX idx_ctpn_phieu            ON chi_tiet_phieu_nhap(ma_phieu_nhap);
CREATE INDEX idx_ctpn_phu_tung         ON chi_tiet_phieu_nhap(ma_phu_tung);
CREATE INDEX idx_hd_trang_thai         ON hoa_don(trang_thai_thanh_toan);
CREATE INDEX idx_tt_hoa_don            ON thanh_toan(ma_hoa_don);

-- ------------------------------------------------------------
-- 7. Trigger đưa quy tắc nghiệp vụ xuống CSDL
-- ------------------------------------------------------------

-- 7.1 Hạng mục dịch vụ chỉ được giao cho nhân viên có vai trò Kỹ thuật viên
CREATE OR REPLACE FUNCTION fn_kiem_tra_ktv() RETURNS trigger AS $$
BEGIN
    IF NEW.ma_ktv_thuc_hien IS NOT NULL THEN
        IF NOT EXISTS (
            SELECT 1
            FROM tai_khoan tk
            JOIN vai_tro vt ON vt.ma_vai_tro = tk.ma_vai_tro
            JOIN nhan_vien nv ON nv.ma_nv = tk.ma_nv
            WHERE tk.ma_nv = NEW.ma_ktv_thuc_hien
              AND vt.ten_vai_tro = 'KY_THUAT_VIEN'
              AND nv.trang_thai_lam_viec = TRUE
        ) THEN
            RAISE EXCEPTION 'Nhân viên % không phải Kỹ thuật viên đang làm việc', NEW.ma_ktv_thuc_hien;
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_ctdv_kiem_tra_ktv
    BEFORE INSERT OR UPDATE OF ma_ktv_thuc_hien ON chi_tiet_dich_vu
    FOR EACH ROW EXECUTE FUNCTION fn_kiem_tra_ktv();

-- 7.2 Tổng số lượng hoàn trả không vượt số lượng đã xuất
CREATE OR REPLACE FUNCTION fn_kiem_tra_hoan_tra() RETURNS trigger AS $$
DECLARE
    v_da_xuat INT;
    v_da_tra  INT;
BEGIN
    -- Khóa dòng chi tiết xuất để hai lần hoàn trả đồng thời không vượt số lượng
    SELECT so_luong_xuat INTO v_da_xuat
    FROM chi_tiet_phu_tung_su_dung
    WHERE ma_ctpt = NEW.ma_ctpt
    FOR UPDATE;

    SELECT COALESCE(SUM(so_luong_tra), 0) INTO v_da_tra
    FROM hoan_tra_phu_tung
    WHERE ma_ctpt = NEW.ma_ctpt
      AND (TG_OP = 'INSERT' OR ma_hoan_tra <> NEW.ma_hoan_tra);

    IF v_da_tra + NEW.so_luong_tra > v_da_xuat THEN
        RAISE EXCEPTION 'Số lượng hoàn trả vượt số lượng đã xuất (đã xuất %, đã trả %, trả thêm %)',
            v_da_xuat, v_da_tra, NEW.so_luong_tra;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_hoan_tra_kiem_tra
    BEFORE INSERT OR UPDATE OF so_luong_tra ON hoan_tra_phu_tung
    FOR EACH ROW EXECUTE FUNCTION fn_kiem_tra_hoan_tra();

-- 7.3 Tổng đã thu không vượt tổng thanh toán (khóa dòng hóa đơn)
CREATE OR REPLACE FUNCTION fn_kiem_tra_thanh_toan() RETURNS trigger AS $$
DECLARE
    v_tong_hd  NUMERIC(12,2);
    v_da_thu   NUMERIC(12,2);
BEGIN
    SELECT tong_thanh_toan INTO v_tong_hd
    FROM hoa_don
    WHERE ma_hoa_don = NEW.ma_hoa_don
    FOR UPDATE;

    SELECT COALESCE(SUM(so_tien_thu), 0) INTO v_da_thu
    FROM thanh_toan
    WHERE ma_hoa_don = NEW.ma_hoa_don
      AND (TG_OP = 'INSERT' OR ma_thanh_toan <> NEW.ma_thanh_toan);

    IF v_da_thu + NEW.so_tien_thu > v_tong_hd THEN
        RAISE EXCEPTION 'Số tiền thu vượt số còn phải thu (tổng %, đã thu %, thu thêm %)',
            v_tong_hd, v_da_thu, NEW.so_tien_thu;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_thanh_toan_kiem_tra
    BEFORE INSERT OR UPDATE OF so_tien_thu ON thanh_toan
    FOR EACH ROW EXECUTE FUNCTION fn_kiem_tra_thanh_toan();

-- ------------------------------------------------------------
-- 8. View hỗ trợ báo cáo và công nợ
-- ------------------------------------------------------------
CREATE VIEW v_cong_no_hoa_don AS
SELECT
    hd.ma_hoa_don,
    hd.ma_psc,
    hd.tong_thanh_toan,
    COALESCE(SUM(tt.so_tien_thu), 0)                      AS tong_da_thu,
    hd.tong_thanh_toan - COALESCE(SUM(tt.so_tien_thu), 0) AS so_con_no,
    hd.trang_thai_thanh_toan
FROM hoa_don hd
LEFT JOIN thanh_toan tt ON tt.ma_hoa_don = hd.ma_hoa_don
GROUP BY hd.ma_hoa_don, hd.ma_psc, hd.tong_thanh_toan, hd.trang_thai_thanh_toan;

-- Số lượng phụ tùng thực dùng cho từng dòng xuất (đã trừ hoàn trả)
CREATE VIEW v_phu_tung_thuc_dung AS
SELECT
    ct.ma_ctpt,
    ct.ma_psc,
    ct.ma_phu_tung,
    ct.so_luong_xuat,
    COALESCE(SUM(ht.so_luong_tra), 0)                    AS so_luong_da_tra,
    ct.so_luong_xuat - COALESCE(SUM(ht.so_luong_tra), 0) AS so_luong_thuc_dung,
    ct.don_gia_ban_thoi_diem,
    (ct.so_luong_xuat - COALESCE(SUM(ht.so_luong_tra), 0)) * ct.don_gia_ban_thoi_diem AS thanh_tien_thuc
FROM chi_tiet_phu_tung_su_dung ct
LEFT JOIN hoan_tra_phu_tung ht ON ht.ma_ctpt = ct.ma_ctpt
GROUP BY ct.ma_ctpt, ct.ma_psc, ct.ma_phu_tung, ct.so_luong_xuat, ct.don_gia_ban_thoi_diem;

COMMIT;
