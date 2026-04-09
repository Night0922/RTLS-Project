"""
src/main.py

CLI entrypoint for the RTLS take-home pipeline.

Commands:
  - init:        create schema
  - ingest:      ingest a vendor JSON file into positions_raw
  - load-zones:  load zones.json into zones
  - normalize:   normalize positions_raw -> positions
  - derive-zones: derive zone enter/exit events -> zone_events
  - show:        debug-print a table
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from typing import Optional, List

from src.db import db_connect, db_init
from src.ingestion.ingest import ingest_file
from src.util.printing import show_table
from src.loaders.zones_loader import load_zones
from src.normalization.normalize import normalize_positions
from src.normalization.policy import NormalizationConfig
from src.derivation.zones import derive_zone_events


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rtls",
        description="RTLS pipeline: ingest -> normalize -> derive events",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize database schema")
    p_init.add_argument("--db", required=True, help="Path to sqlite db file")

    p_ingest = sub.add_parser("ingest", help="Ingest vendor file into positions_raw")
    p_ingest.add_argument("--db", required=True)
    p_ingest.add_argument("--provider", required=True, choices=["navigine", "webhook"])
    p_ingest.add_argument("--input", required=True, help="Path to vendor_*.json")
    p_ingest.add_argument("--max-retries", type=int, default=3)

    p_zones = sub.add_parser("load-zones", help="Load zones.json into zones table")
    p_zones.add_argument("--db", required=True)
    p_zones.add_argument("--zones", required=True, help="Path to zones.json")

    p_norm = sub.add_parser("normalize", help="Normalize positions_raw into positions")
    p_norm.add_argument("--db", required=True)
    p_norm.add_argument("--accuracy-threshold", type=float, default=5.0)
    p_norm.add_argument("--jitter-time", type=float, default=2.0)
    p_norm.add_argument("--jitter-dist", type=float, default=1.0)
    p_norm.add_argument("--floor-jump-time", type=float, default=20.0)
    p_norm.add_argument("--floor-revert-window", type=float, default=30.0)

    p_derive = sub.add_parser("derive-zones", help="Derive zone enter/exit events")
    p_derive.add_argument("--db", required=True)

    p_show = sub.add_parser("show", help="Show rows from a table (debug)")
    p_show.add_argument("--db", required=True)
    p_show.add_argument(
        "--table",
        required=True,
        choices=["positions_raw", "positions", "zones", "zone_events"],
    )
    p_show.add_argument("--limit", type=int, default=20)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    conn = db_connect()

    if args.cmd == "init":
        db_init(conn)
        print(f"Initialized DB: {args.db}")
        return 0

    if args.cmd == "ingest":
        db_init(conn)
        inserted, skipped = ingest_file(
            conn=conn,
            provider=args.provider,
            input_path=args.input,
            max_retries=args.max_retries,
        )
        print(f"Ingested provider={args.provider} file={args.input}")
        print(f"Inserted: {inserted}, Skipped(deduped): {skipped}")
        return 0
    if args.cmd == "show":
        db_init(conn)
        show_table(conn=conn, table=args.table, limit=args.limit)
        return 0

    if args.cmd == "load-zones":
        db_init(conn)
        n = load_zones(conn=conn, zones_path=args.zones)
        print(f"Loaded {n} zones from {args.zones}")
        return 0

    if args.cmd == "normalize":
        db_init(conn)
        cfg = NormalizationConfig(
            low_accuracy_threshold_m=args.accuracy_threshold,
            jitter_time_s=args.jitter_time,
            jitter_dist_m=args.jitter_dist,
            floor_jump_time_s=args.floor_jump_time,
            floor_jump_revert_window_s=args.floor_revert_window,
        )
        n = normalize_positions(conn=conn, cfg=cfg)
        print(f"Normalization complete (rows processed ~{n}).")
        return 0

    if args.cmd == "derive-zones":
        db_init(conn)
        n = derive_zone_events(conn=conn)
        print(f"Derived zone events (transitions processed ~{n}).")
        return 0
  
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())