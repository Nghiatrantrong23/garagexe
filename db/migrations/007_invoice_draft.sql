ALTER TABLE hoa_don ADD COLUMN la_ban_nhap BOOLEAN NOT NULL DEFAULT FALSE;

CREATE OR REPLACE VIEW v_cong_no_hoa_don AS
SELECT hd.ma_hoa_don,hd.ma_psc,hd.tong_thanh_toan,
    COALESCE(SUM(tt.so_tien_thu),0) AS tong_da_thu,
    hd.tong_thanh_toan-COALESCE(SUM(tt.so_tien_thu),0) AS so_con_no,
    hd.trang_thai_thanh_toan
FROM hoa_don hd LEFT JOIN thanh_toan tt USING(ma_hoa_don)
WHERE NOT hd.la_ban_nhap
GROUP BY hd.ma_hoa_don,hd.ma_psc,hd.tong_thanh_toan,hd.trang_thai_thanh_toan;

CREATE FUNCTION fn_chan_thu_hoa_don_nhap() RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF (SELECT la_ban_nhap FROM hoa_don WHERE ma_hoa_don=NEW.ma_hoa_don FOR SHARE) THEN
        RAISE EXCEPTION 'Cần chốt hóa đơn trước khi thu tiền.';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER trg_chan_thu_hoa_don_nhap BEFORE INSERT OR UPDATE OF ma_hoa_don,so_tien_thu
ON thanh_toan FOR EACH ROW EXECUTE FUNCTION fn_chan_thu_hoa_don_nhap();
