CREATE FUNCTION chuan_hoa_bien_so(value TEXT) RETURNS TEXT LANGUAGE sql IMMUTABLE STRICT AS $$
    SELECT regexp_replace(upper(value),'[^A-Z0-9]','','g')
$$;
CREATE UNIQUE INDEX uq_xe_bien_so_chuan ON xe(chuan_hoa_bien_so(bien_so));
CREATE TABLE lich_su_bien_so (
    id BIGSERIAL PRIMARY KEY,
    bien_so_xe VARCHAR(20) NOT NULL REFERENCES xe(bien_so) ON UPDATE CASCADE,
    bien_so_cu VARCHAR(20) NOT NULL,
    bien_so_moi VARCHAR(20) NOT NULL,
    ly_do TEXT NOT NULL CHECK (btrim(ly_do)<>''),
    ma_nv INT NOT NULL REFERENCES nhan_vien(ma_nv),
    doi_luc TIMESTAMP NOT NULL DEFAULT LOCALTIMESTAMP
);
CREATE INDEX idx_lich_su_bien_so_xe ON lich_su_bien_so(bien_so_xe,doi_luc DESC);
