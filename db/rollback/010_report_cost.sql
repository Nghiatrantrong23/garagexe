BEGIN;
SELECT pg_advisory_xact_lock(1479202611);
DROP VIEW v_gio_sua_chua_chinh_xac;
DROP VIEW v_chi_phi_cong_bao_cao;
ALTER TABLE cau_hinh_hoa_don DROP COLUMN don_gia_gio_tho;
DELETE FROM garage_migration WHERE ten='010_report_cost.sql';
COMMIT;
