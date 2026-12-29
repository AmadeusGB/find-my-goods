BEGIN;

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS image_data (
    id SERIAL PRIMARY KEY,
    image_id UUID NOT NULL,
    s3_url TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    timestamp TIMESTAMPTZ NOT NULL,
    utc_offset_seconds INTEGER NOT NULL DEFAULT 0,
    location TEXT NOT NULL,
    vector vector(512) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Keep existing 2024 rows and accept any date in an upgraded database.
DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_partitioned_table WHERE partrelid = 'image_data'::regclass) THEN
        CREATE TABLE IF NOT EXISTS image_data_default PARTITION OF image_data DEFAULT;
    END IF;
END;
$$;

ALTER TABLE image_data ADD COLUMN IF NOT EXISTS utc_offset_seconds INTEGER NOT NULL DEFAULT 0;
DROP TRIGGER IF EXISTS ensure_consistent_timestamps ON image_data;
DROP FUNCTION IF EXISTS set_consistent_timestamps();
DROP TRIGGER IF EXISTS image_data_insert_trigger ON image_data;
DROP FUNCTION IF EXISTS notify_image_data_insert();
DROP INDEX IF EXISTS idx_vector;

CREATE INDEX IF NOT EXISTS idx_image_id ON image_data (image_id);

CREATE OR REPLACE FUNCTION update_timestamp()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE TRIGGER set_timestamp
BEFORE UPDATE ON image_data
FOR EACH ROW
EXECUTE FUNCTION update_timestamp();

COMMIT;
