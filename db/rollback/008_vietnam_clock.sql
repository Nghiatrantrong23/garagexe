BEGIN;
SELECT pg_advisory_xact_lock(1479202611);
DO $$
DECLARE
    item RECORD;
BEGIN
    FOR item IN
        SELECT table_name,string_agg(format('%1$I=%1$I AT TIME ZONE %2$L AT TIME ZONE %3$L',
            column_name,'Asia/Ho_Chi_Minh','America/Los_Angeles'),', ') AS assignments
        FROM information_schema.columns
        WHERE table_schema=current_schema() AND data_type='timestamp without time zone'
        AND table_name IN (SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                           WHERE n.nspname=current_schema() AND c.relkind='r')
        GROUP BY table_name ORDER BY table_name
    LOOP
        EXECUTE format('UPDATE %I SET %s', item.table_name,item.assignments);
    END LOOP;
END $$;
DELETE FROM garage_migration WHERE ten='008_vietnam_clock.sql';
COMMIT;
