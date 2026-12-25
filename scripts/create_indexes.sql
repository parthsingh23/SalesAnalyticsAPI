-- Run this script directly in the Supabase SQL Editor (outside a transaction block
-- because CREATE INDEX CONCURRENTLY cannot run inside BEGIN/COMMIT).
-- Safe to re-run: all statements use IF NOT EXISTS.

-- 1. Indexes for Sale analytics filters and groupings (~190k rows)
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_sale_date ON sale (date);
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_sale_sku ON sale (sku);
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_sale_category ON sale (category);
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_sale_channel ON sale (channel);
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_sale_region ON sale (region);

-- Composite indexes for date-filtered GROUP BY queries
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_sale_date_category ON sale (date, category);
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_sale_date_sku ON sale (date, sku);

-- 2. Unique index for Product.product_id (verify no duplicates first)
CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS uq_product_product_id
    ON product (product_id);

-- 3. Trigram GIN indexes for fast case-insensitive substring search (ILIKE '%term%')
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_product_product_id_trgm
    ON product USING gin (product_id gin_trgm_ops);
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_product_product_name_trgm
    ON product USING gin (product_name gin_trgm_ops);
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_product_brand_name_trgm
    ON product USING gin (brand_name gin_trgm_ops);
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_product_category_trgm
    ON product USING gin (category gin_trgm_ops);
