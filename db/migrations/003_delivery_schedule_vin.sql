-- CT09, CT12. Keep historic identifiers and enforce uniqueness on their normalized form.
ALTER TABLE phieu_sua_chua ADD COLUMN hen_giao_luc TIMESTAMP;
ALTER TABLE phieu_sua_chua ADD COLUMN muc_uu_tien SMALLINT NOT NULL DEFAULT 0 CHECK (muc_uu_tien BETWEEN 0 AND 2);
CREATE INDEX idx_psc_hen_giao ON phieu_sua_chua(hen_giao_luc) WHERE hen_giao_luc IS NOT NULL;
CREATE VIEW v_hen_giao AS
SELECT p.ma_psc,
    (p.hen_giao_luc IS NOT NULL AND p.hen_giao_luc<CURRENT_TIMESTAMP
        AND p.trang_thai_sua_chua NOT IN ('DA_HUY','DA_DONG','DA_GIAO_CON_NO')
        AND NOT p.da_giao_theo_phien_ban_cu AND g.ma_psc IS NULL) AS qua_hen
FROM phieu_sua_chua p LEFT JOIN giao_xe g USING(ma_psc);

CREATE FUNCTION chuan_hoa_vin(vin TEXT) RETURNS TEXT
LANGUAGE SQL IMMUTABLE STRICT AS $$
    SELECT NULLIF(upper(regexp_replace(vin,'[[:space:]-]','','g')), '')
$$;
DO $$
DECLARE conflicts TEXT;
BEGIN
    SELECT string_agg(vin || ' → ' || plates, E'\n' ORDER BY vin) INTO conflicts
    FROM (
        SELECT chuan_hoa_vin(so_khung) AS vin, string_agg(bien_so, ', ' ORDER BY bien_so) AS plates
        FROM xe WHERE chuan_hoa_vin(so_khung) IS NOT NULL
        GROUP BY chuan_hoa_vin(so_khung) HAVING COUNT(*)>1
    ) duplicate;
    IF conflicts IS NOT NULL THEN
        RAISE EXCEPTION 'VIN trùng sau chuẩn hóa. Hãy đối chiếu hồ sơ trước khi nâng cấp: %', conflicts;
    END IF;
END $$;
CREATE UNIQUE INDEX uq_xe_vin_chuan_hoa ON xe(chuan_hoa_vin(so_khung));
