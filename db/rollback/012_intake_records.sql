BEGIN;
SELECT pg_advisory_xact_lock(1479202611);
DROP TABLE anh_bien_ban_tiep_nhan;
ALTER TABLE phieu_sua_chua DROP COLUMN hen_giao_goc_luc;
ALTER TABLE phieu_tiep_nhan DROP COLUMN nguoi_mang_xe,DROP COLUMN so_chia_khoa,
    DROP COLUMN giu_phu_tung_cu,DROP COLUMN hu_hong,DROP COLUMN chu_ky;
DELETE FROM garage_migration WHERE ten='012_intake_records.sql';
COMMIT;
