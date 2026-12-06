-- ============================================================
-- DỮ LIỆU MẪU ĐỂ TEST - chạy sau schema.sql
-- Mật khẩu của TẤT CẢ tài khoản mẫu: 123456 (băm bcrypt)
-- Đổi mật khẩu trước khi dùng thật.
-- ============================================================

BEGIN;

INSERT INTO vai_tro (ten_vai_tro, mo_ta) VALUES
 ('CHU_GARAGE',    'Chủ garage, quản trị toàn hệ thống'),
 ('TIEP_NHAN',     'Nhân viên tiếp nhận, báo giá, hóa đơn'),
 ('KY_THUAT_VIEN', 'Kỹ thuật viên chẩn đoán và sửa chữa'),
 ('NHAN_VIEN_KHO', 'Nhân viên kho phụ tùng');

INSERT INTO nhan_vien (ho_ten, so_dien_thoai, email) VALUES
 ('Nguyễn Văn Chủ',   '0900000001', 'chu@garage.local'),
 ('Trần Thị Tiếp',    '0900000002', 'tiepnhan@garage.local'),
 ('Lê Văn Thợ A',     '0900000003', 'ktv1@garage.local'),
 ('Phạm Văn Thợ B',   '0900000004', 'ktv2@garage.local'),
 ('Hoàng Thị Kho',    '0900000005', 'kho@garage.local');

INSERT INTO tai_khoan (ma_nv, ma_vai_tro, ten_dang_nhap, mat_khau_hash)
SELECT nv.ma_nv, vt.ma_vai_tro, v.ten_dn, '$2b$12$Si8CXM4yp7dFHs9Yiu5jYOyKNZNWcE7feUkSNIXkbDopKhSY1fFcS'
FROM (VALUES
    ('0900000001', 'CHU_GARAGE',    'chu'),
    ('0900000002', 'TIEP_NHAN',     'tiepnhan'),
    ('0900000003', 'KY_THUAT_VIEN', 'ktv1'),
    ('0900000004', 'KY_THUAT_VIEN', 'ktv2'),
    ('0900000005', 'NHAN_VIEN_KHO', 'kho')
) AS v(sdt, ten_vai_tro, ten_dn)
JOIN nhan_vien nv ON nv.so_dien_thoai = v.sdt
JOIN vai_tro   vt ON vt.ten_vai_tro  = v.ten_vai_tro;

INSERT INTO hang_xe (ten_hang_xe, xuat_xu) VALUES
 ('Toyota',  'Nhật Bản'),
 ('Honda',   'Nhật Bản'),
 ('Hyundai', 'Hàn Quốc'),
 ('Ford',    'Mỹ'),
 ('Mazda',   'Nhật Bản');

INSERT INTO khach_hang (ho_ten, so_dien_thoai, dia_chi, email) VALUES
 ('Nguyễn Minh Khách', '0911000001', 'Bến Cầu, Tây Ninh', NULL),
 ('Trần Quốc Hùng',    '0911000002', 'Gò Dầu, Tây Ninh',  NULL);

INSERT INTO xe (bien_so, ma_kh, ma_hang_xe, doi_xe, nam_san_xuat, mau_sac)
VALUES
 ('70A-123.45', (SELECT ma_kh FROM khach_hang WHERE so_dien_thoai='0911000001'),
                (SELECT ma_hang_xe FROM hang_xe WHERE ten_hang_xe='Toyota'),  'Vios 1.5G', 2019, 'Trắng'),
 ('70B-678.90', (SELECT ma_kh FROM khach_hang WHERE so_dien_thoai='0911000002'),
                (SELECT ma_hang_xe FROM hang_xe WHERE ten_hang_xe='Honda'),   'CR-V 1.5L',  2021, 'Đen');

INSERT INTO dich_vu (ten_dich_vu, don_gia_cong_hien_tai, thoi_gian_dinh_muc_gio) VALUES
 ('Thay dầu động cơ',            100000, 0.5),
 ('Thay má phanh trước',         200000, 1.0),
 ('Thay lọc gió động cơ',         50000, 0.3),
 ('Cân chỉnh thước lái',         300000, 1.5),
 ('Chẩn đoán lỗi động cơ',       150000, 1.0),
 ('Bảo dưỡng định kỳ 10.000 km', 400000, 2.0);

INSERT INTO nha_cung_cap (ten_ncc, so_dien_thoai, dia_chi) VALUES
 ('Công ty Phụ tùng Miền Nam', '0281234567', 'TP. Hồ Chí Minh'),
 ('Đại lý Phụ tùng Tây Ninh',  '0276123456', 'TP. Tây Ninh');

INSERT INTO phu_tung (ten_phu_tung, don_vi_tinh, so_luong_ton, muc_ton_toi_thieu,
                      don_gia_nhap_gan_nhat, don_gia_ban_hien_tai) VALUES
 ('Dầu nhớt 5W-30 (lít)',  'lít',  40, 10,  120000, 160000),
 ('Má phanh trước',        'bộ',   10,  3,  450000, 600000),
 ('Lọc gió động cơ',       'cái',  15,  5,   90000, 130000),
 ('Lọc dầu',               'cái',  20,  5,   60000,  90000),
 ('Bugi',                  'cái',   4,  8,   80000, 120000);  -- cố ý thấp hơn mức tối thiểu để test cảnh báo

COMMIT;
