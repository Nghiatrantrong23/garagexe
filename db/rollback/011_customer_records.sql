BEGIN;
SELECT pg_advisory_xact_lock(1479202611);
DO $$ BEGIN
    IF EXISTS(SELECT 1 FROM khach_hang WHERE so_dien_thoai IS NULL) THEN
        RAISE EXCEPTION 'Cần bổ sung SĐT cho khách chưa có SĐT trước khi hoàn tác.';
    END IF;
END $$;
DROP TABLE nhat_ky_garage, lien_he_khach_hang, lich_su_chu_xe;
ALTER TABLE xe DROP COLUMN han_dang_kiem, DROP COLUMN han_bao_hiem;
ALTER TABLE phieu_tiep_nhan DROP COLUMN ma_kh_tiep_nhan;
ALTER TABLE khach_hang ALTER COLUMN so_dien_thoai SET NOT NULL,
    DROP COLUMN loai_khach, DROP COLUMN ma_so_thue, DROP COLUMN ten_xuat_hoa_don;
DELETE FROM garage_migration WHERE ten='011_customer_records.sql';
COMMIT;
