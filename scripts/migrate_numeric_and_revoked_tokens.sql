-- Run in Supabase SQL Editor (safe to re-run for table/indexes).
-- Converts monetary columns from float to exact NUMERIC(12, 2)
-- and ensures the revokedtoken table exists for logout/refresh rotation.

ALTER TABLE sale
    ALTER COLUMN price_unit TYPE NUMERIC(12, 2) USING ROUND(price_unit::numeric, 2);

ALTER TABLE product
    ALTER COLUMN mrp TYPE NUMERIC(12, 2) USING ROUND(mrp::numeric, 2),
    ALTER COLUMN sell_price TYPE NUMERIC(12, 2) USING ROUND(sell_price::numeric, 2);

CREATE TABLE IF NOT EXISTS revokedtoken (
    id SERIAL PRIMARY KEY,
    jti VARCHAR NOT NULL UNIQUE,
    expires_at TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_revokedtoken_jti ON revokedtoken (jti);
CREATE INDEX IF NOT EXISTS ix_revokedtoken_expires_at ON revokedtoken (expires_at);
