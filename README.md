# RTLS Backend - Real-Time Location Intelligence

This project implements the core backend layers of a Real-Time Location System (RTLS):

- **Layer A** – Ingestion & Adapter Abstraction
- **Layer B** – Normalization & Quality Policy
- **Layer C** – Derived Events (Zone Enter/Exit)
- **Facility Data Model** (PostgreSQL backbone)

The system ingests vendor position pings, normalizes them into canonical positions, and derives zone enter/exit events with dwell time.

## Architecture

```
Vendor JSON
    ↓
Adapter (Provider Abstraction)
    ↓
positions_raw (idempotent ingestion)
    ↓
Normalization Policy
    ↓
positions (quality-aware canonical positions)
    ↓
Geometry Engine
    ↓
zone_events (enter/exit + dwell)
```


## Design Decisions

### Adapter Abstraction

Each vendor format is mapped into a canonical `RawPosition` type.

- Vendor independence
- Clean separation of ingestion from business logic
- Easy extensibility

### Idempotent Ingestion

- **Handled via:** `source_payload_hash`, `(source_provider, source_event_id)` uniqueness, `ON CONFLICT DO NOTHING`
- **Allows:** Safe replay, retry tolerance, deduplication, out-of-order ingestion

### Normalization Policy

- **Low accuracy:** Flag points where `accuracy_m > threshold`
- **Jitter smoothing:** If movement < N meters within T seconds → hold previous position
- **Floor jump detection:** If floor changes and reverts within short window → mark ambiguous

### Derived Zone Events

- **Uses:** Ray-casting point-in-polygon, deterministic zone selection, stateful actor traversal
- **Emits:** `actor_id`, `zone_id`, `enter_ts`, `exit_ts`, `dwell_seconds`, `confidence`
- **Idempotency:** `sha256(actor_id, zone_id, enter_ts)`

**Database tables:** `positions_raw`, `positions`, `zones`, `zone_events`, `assets`, `asset_visits`

---

## Setup

**IMPORTANT!** Before run the project, copy the mock data files into `backend\data\` folder.

**Install dependencies:**

```bash
pip install psycopg[binary] python-dotenv pytest
```

**Configure environment** (copy `.env.example` or create `.env`):

```bash
DB_HOST=localhost
DB_PORT=5432
DB_NAME=rtls_db
DB_USER=rtls_user
DB_PASSWORD=rtls_pass
```

**PostgreSQL 15+:** If you see "permission denied for schema public", run once as superuser:

```bash
sudo -u postgres psql -d rtls_db -f scripts/setup_db.sql
```

**Initialize schema:**

```bash
python -m src.main init
```

## Ingestion

**Navigine:**

```bash
python -m src.main ingest --provider navigine --input data/vendor_navigine_positions.json --db rtls_db
```

**Webhook:**

```bash
python -m src.main ingest --provider webhook --input data/vendor_webhook_positions.json --db rtls_db
```

**Load zones:**

```bash
python -m src.main load-zones --zones data/zones.json --db rtls_db
```

**Normalize positions:**

```bash
python -m src.main normalize --db rtls_db
```

**Derive zone events:**

```bash
python -m src.main derive-zones --db rtls_db
```

**Inspect tables:**

```bash
python -m src.main show --table positions_raw --db rtls_db --limit 10
python -m src.main show --table positions --db rtls_db --limit 10
python -m src.main show --table zone_events --db rtls_db  --limit 10
```

---

## Testing

**Run all tests:**

```bash
pytest
```

**Run from project root** (so `src` and test paths resolve). Unit-only examples:

```bash
pytest tests/test_time_hashing.py tests/test_geometry.py
```

## Facility Data Model(Backbone)

### Canonical Facility Model

- The system is designed around a hierarchical facility structure that connects physical space, actors, and event streams.
- The physical model follows a Facility → Building → Floor → Map → Zone hierarchy.
- The platform maintains an append-only event model consisting of raw and derived streams.
- Only the event-stream subset is implemented in this take-home; facility/work-order tables are conceptual.

**Note**: To preview the ER Diagram, you need to install `Markdown Preview Mermaid Support` extension in VSCode.

```mermaid
erDiagram
  FACILITIES ||--o{ BUILDINGS : contains
  BUILDINGS  ||--o{ FLOORS    : contains
  FLOORS     ||--o{ MAPS      : has
  FLOORS     ||--o{ ZONES     : defines

  ACTORS     ||--o{ POSITIONS_RAW : emits
  ACTORS     ||--o{ POSITIONS     : has
  ACTORS     ||--o{ ZONE_EVENTS   : triggers
  ZONES      ||--o{ ZONE_EVENTS   : produces

  FLOORS     ||--o{ ASSETS        : hosts
  ACTORS     ||--o{ ASSET_VISITS  : visits
  ASSETS     ||--o{ ASSET_VISITS  : visited_by

  ACTORS     ||--o{ WORK_ORDERS   : assigned
  ZONES      ||--o{ WORK_ORDERS   : scoped_to

  FACILITIES {
    uuid facility_id PK
    text name
  }

  BUILDINGS {
    uuid building_id PK
    uuid facility_id FK
    text name
  }

  FLOORS {
    text floor_id PK
    uuid building_id FK
    int level
    text name
  }

  MAPS {
    uuid map_id PK
    text floor_id FK
    text coordinate_system
    numeric width_m
    numeric height_m
  }

  ZONES {
    text zone_id PK
    text floor_id FK
    text name
    text type
    jsonb polygon
  }

  ACTORS {
    text actor_id PK
    text name
    text role
  }

  ASSETS {
    text asset_id PK
    text floor_id FK
    numeric x_m
    numeric y_m
    text name
  }

  WORK_ORDERS {
    uuid work_order_id PK
    text actor_id FK
    text zone_id FK
    timestamp created_at
    timestamp completed_at
  }

  POSITIONS_RAW {
    bigint id PK
    text actor_id FK
    numeric x_m
    numeric y_m
    text floor_id FK
    numeric accuracy_m
    timestamp ts_utc
    text source_provider
    text source_event_id
    text source_payload_hash
  }

  POSITIONS {
    bigint id PK
    text actor_id FK
    timestamp ts_utc
    numeric x_m
    numeric y_m
    text floor_id FK
    numeric accuracy_m
    text quality_flag
    text source_payload_hash
  }

  ZONE_EVENTS {
    bigint id PK
    text actor_id FK
    text zone_id FK
    timestamp enter_ts_utc
    timestamp exit_ts_utc
    int dwell_seconds
    numeric confidence
    text idempotency_key
  }

  ASSET_VISITS {
    bigint id PK
    text actor_id FK
    text asset_id FK
    timestamp start_ts_utc
    timestamp end_ts_utc
    numeric min_distance_m
    text idempotency_key
  }
```

### Query Design

**Query: Where was Technician A between 2–4pm?**

This query returns a time-ordered stream of normalized positions for an actor in a time window.

```sql
SELECT
    p.actor_id,
    p.ts_utc,
    p.x_m,
    p.y_m,
    p.floor_id,
    p.quality_flag
FROM positions p
WHERE p.actor_id = 'tech-101'
  AND p.ts_utc BETWEEN '2025-01-01 14:00:00'
                    AND '2025-01-01 16:00:00'
ORDER BY p.ts_utc ASC;
```

Below query returns zone dwell events instead of raw positions.

```sql
SELECT
    z.name AS zone_name,
    ze.enter_ts_utc,
    ze.exit_ts_utc,
    ze.dwell_seconds
FROM zone_events ze
JOIN zones z ON ze.zone_id = z.zone_id
WHERE ze.actor_id = 'tech-101'
  AND ze.enter_ts_utc >= '2025-01-01 14:00:00'
  AND ze.exit_ts_utc <= '2025-01-01 16:00:00'
ORDER BY ze.enter_ts_utc;
```

## Bonus — Health Signals & Observability

To ensure the RTLS backend is *reliable and production-ready*, the system exposes key operational signals across ingestion, normalization, and derived layers.

### Ingestion (Layer A)

- **Ingestion Lag** — `now() - max(ts_utc)` from `positions_raw` to detect stale or missing data.
- **Throughput per Provider** — events per minute grouped by `source_provider` to detect outages.
- **Deduplication Rate** — count of rejected inserts due to unique constraints to detect retry storms.

### Normalization (Layer B)

- **Quality Flag Distribution** — percentage of `ok`, `low_accuracy`, `smoothed`, `floor_ambiguous`, `unknown`.
- **Floor Jump Frequency** — number of ambiguous floor transitions per actor/hour.
- **Coverage per Floor/Zone** — event counts grouped by floor or zone to detect dead areas.

### Derived Events (Layer C)

- **Zone Transition Rate** — excessive enter/exit cycles may indicate jitter.
- **Dwell Duration Distribution** — abnormal dwell patterns may indicate missing exits or late data.

These signals ensure the system remains observable, idempotent, and resilient to vendor failures and late-arriving data.

## Completion Summary

- Adapter abstraction implemented
- Idempotent ingestion implemented
- Normalization policy implemented
- Zone enter/exit derivation implemented
- PostgreSQL facility backbone modeled
- Test suite included



