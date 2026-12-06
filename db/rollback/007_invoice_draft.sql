BEGIN;
SELECT pg_advisory_xact_lock(1479202611);
DROP TRIGGER trg_chan_thu_hoa_don_nhap ON thanh_toan;
DROP FUNCTION fn_chan_thu_hoa_don_nhap();
-- Drafts are regenerated at issuance. Keep all issued invoices and collections.
DELETE FROM hoa_don WHERE la_ban_nhap;
CREATE OR REPLACE VIEW v_cong_no_hoa_don AS
SELECT hd.ma_hoa_don,hd.ma_psc,hd.tong_thanh_toan,
    COALESCE(SUM(tt.so_tien_thu),0) AS tong_da_thu,
    hd.tong_thanh_toan-COALESCE(SUM(tt.so_tien_thu),0) AS so_con_no,
    hd.trang_thai_thanh_toan
FROM hoa_don hd LEFT JOIN thanh_toan tt USING(ma_hoa_don)
GROUP BY hd.ma_hoa_don,hd.ma_psc,hd.tong_thanh_toan,hd.trang_thai_thanh_toan;
ALTER TABLE hoa_don DROP COLUMN la_ban_nhap;
DELETE FROM garage_migration WHERE ten='007_invoice_draft.sql';
COMMIT;
