-- =====================================================
-- RTLS Take-Home Schema (PostgreSQL)
-- =====================================================

-- Enable extension if you later want PostGIS (optional)
-- CREATE EXTENSION IF NOT EXISTS postgis;

-- =====================================================
-- Layer A: Raw Positions (Ingestion)
-- =====================================================

CREATE TABLE IF NOT EXISTS positions_raw (
    id BIGSERIAL PRIMARY KEY,

    actor_id TEXT NOT NULL,
    ts_utc TIMESTAMPTZ NOT NULL,
    x DOUBLE PRECISION NOT NULL,
    y DOUBLE PRECISION NOT NULL,
    floor_id TEXT NOT NULL,
    accuracy_m DOUBLE PRECISION NOT NULL,

    source_provider TEXT NOT NULL,
    source_event_id TEXT,
    source_payload_json JSONB NOT NULL,
    source_payload_hash TEXT NOT NULL,

    ingested_at_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Dedupe Strategy
CREATE UNIQUE INDEX IF NOT EXISTS ux_positions_raw_provider_event
ON positions_raw (source_provider, source_event_id);

CREATE UNIQUE INDEX IF NOT EXISTS ux_positions_raw_payload_hash
ON positions_raw (source_payload_hash);


CREATE INDEX IF NOT EXISTS ix_positions_raw_actor_ts
ON positions_raw(actor_id, ts_utc);


-- =====================================================
-- Layer B: Normalized Positions
-- =====================================================

CREATE TABLE IF NOT EXISTS positions (
    id BIGSERIAL PRIMARY KEY,

    actor_id TEXT NOT NULL,
    ts_utc TIMESTAMPTZ NOT NULL,

    x DOUBLE PRECISION NOT NULL,
    y DOUBLE PRECISION NOT NULL,
    floor_id TEXT NOT NULL,

    accuracy_m DOUBLE PRECISION NOT NULL,
    quality_flag TEXT NOT NULL, -- ok | smoothed | low_accuracy | floor_ambiguous | unknown

    raw_payload_hash TEXT NOT NULL,

    created_at_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Idempotency constraint
CREATE UNIQUE INDEX IF NOT EXISTS ux_positions_actor_ts_rawhash
ON positions(actor_id, ts_utc, raw_payload_hash);

CREATE INDEX IF NOT EXISTS ix_positions_actor_ts
ON positions(actor_id, ts_utc);


-- =====================================================
-- Static Facility Geometry
-- =====================================================

CREATE TABLE IF NOT EXISTS zones (
    zone_id TEXT PRIMARY KEY,
    floor_id TEXT NOT NULL,
    name TEXT NOT NULL,
    type TEXT NOT NULL, -- common | work | restricted
    polygon_json JSONB NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_zones_floor
ON zones(floor_id);


-- =====================================================
-- Derived Zone Events
-- =====================================================

CREATE TABLE IF NOT EXISTS zone_events (
    id BIGSERIAL PRIMARY KEY,

    actor_id TEXT NOT NULL,
    zone_id TEXT NOT NULL REFERENCES zones(zone_id),

    enter_ts_utc TIMESTAMPTZ NOT NULL,
    exit_ts_utc TIMESTAMPTZ,
    dwell_seconds INTEGER,

    confidence DOUBLE PRECISION NOT NULL,

    idempotency_key TEXT NOT NULL,

    created_at_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- One interval per (actor, zone, enter_ts)
CREATE UNIQUE INDEX IF NOT EXISTS ux_zone_events_actor_zone_enter
ON zone_events(actor_id, zone_id, enter_ts_utc);

CREATE UNIQUE INDEX IF NOT EXISTS ux_zone_events_idempotency
ON zone_events(idempotency_key);

CREATE INDEX IF NOT EXISTS ix_zone_events_actor_time
ON zone_events(actor_id, enter_ts_utc);


-- =====================================================
-- Assets (Optional for Proximity)
-- =====================================================

CREATE TABLE IF NOT EXISTS assets (
    asset_id TEXT PRIMARY KEY,
    floor_id TEXT NOT NULL,
    name TEXT NOT NULL,
    x DOUBLE PRECISION NOT NULL,
    y DOUBLE PRECISION NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_assets_floor
ON assets(floor_id);


-- =====================================================
-- Asset Visit Events (Optional)
-- =====================================================

CREATE TABLE IF NOT EXISTS asset_visits (
    id BIGSERIAL PRIMARY KEY,

    actor_id TEXT NOT NULL,
    asset_id TEXT NOT NULL REFERENCES assets(asset_id),

    start_ts_utc TIMESTAMPTZ NOT NULL,
    end_ts_utc TIMESTAMPTZ,
    dwell_seconds INTEGER,
    min_distance_m DOUBLE PRECISION,

    idempotency_key TEXT NOT NULL,

    created_at_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at_utc TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_asset_visits_actor_asset_start
ON asset_visits(actor_id, asset_id, start_ts_utc);

CREATE UNIQUE INDEX IF NOT EXISTS ux_asset_visits_idempotency
ON asset_visits(idempotency_key);

CREATE INDEX IF NOT EXISTS ix_asset_visits_actor_time
ON asset_visits(actor_id, start_ts_utc);