BEGIN;
SELECT pg_advisory_xact_lock(1479202611);
-- Keep the existing registration keys and their related repair records.
-- Export the plate audit before this rollback if it must be retained.
DROP TABLE lich_su_bien_so;
DROP INDEX uq_xe_bien_so_chuan;
DROP FUNCTION chuan_hoa_bien_so(TEXT);
DELETE FROM garage_migration WHERE ten='009_vehicle_registration.sql';
COMMIT;
