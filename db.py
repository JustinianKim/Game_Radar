import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent / "deals.db"


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS deals (
                id TEXT PRIMARY KEY,
                platform TEXT NOT NULL,
                region TEXT NOT NULL,
                title TEXT NOT NULL,
                discount_pct INTEGER NOT NULL,
                sale_price REAL NOT NULL,
                regular_price REAL NOT NULL,
                currency TEXT NOT NULL,
                sale_price_fmt TEXT NOT NULL,
                regular_price_fmt TEXT NOT NULL,
                image_url TEXT,
                store_url TEXT NOT NULL,
                publisher TEXT DEFAULT '',
                is_aaa INTEGER NOT NULL DEFAULT 0,
                aaa_reason TEXT DEFAULT '',
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_deals_filter ON deals (region, platform, discount_pct, is_aaa)"
        )
        conn.commit()


def replace_deals(deals: list[dict[str, Any]]) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        conn.execute("DELETE FROM deals")
        conn.executemany(
            """
            INSERT OR REPLACE INTO deals (
                id, platform, region, title, discount_pct,
                sale_price, regular_price, currency,
                sale_price_fmt, regular_price_fmt,
                image_url, store_url, publisher,
                is_aaa, aaa_reason, updated_at
            ) VALUES (
                :id, :platform, :region, :title, :discount_pct,
                :sale_price, :regular_price, :currency,
                :sale_price_fmt, :regular_price_fmt,
                :image_url, :store_url, :publisher,
                :is_aaa, :aaa_reason, :updated_at
            )
            """,
            [{**d, "updated_at": now} for d in deals],
        )
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('last_updated', ?)",
            (now,),
        )
        conn.commit()


def query_deals(
    regions: list[str] | None = None,
    platforms: list[str] | None = None,
    min_discount: int = 90,
    search: str = "",
) -> tuple[list[dict[str, Any]], str | None]:
    init_db()
    clauses = ["discount_pct >= ?", "is_aaa = 1"]
    params: list[Any] = [min_discount]

    if regions:
        placeholders = ",".join("?" for _ in regions)
        clauses.append(f"region IN ({placeholders})")
        params.extend(regions)
    else:
        return [], get_last_updated()

    if platforms:
        placeholders = ",".join("?" for _ in platforms)
        clauses.append(f"platform IN ({placeholders})")
        params.extend(platforms)
    else:
        return [], get_last_updated()

    if search.strip():
        clauses.append("LOWER(title) LIKE ?")
        params.append(f"%{search.strip().lower()}%")

    sql = (
        "SELECT * FROM deals WHERE "
        + " AND ".join(clauses)
        + " ORDER BY discount_pct DESC, CASE WHEN region = 'kr' THEN 0 ELSE 1 END, regular_price DESC, title ASC"
    )
    with get_conn() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

    # Deduplicate same game across KR and Global (prefer KR which comes first)
    seen_keys: set[tuple[str, str]] = set()
    deduped: list[dict[str, Any]] = []
    for row in rows:
        if row["platform"] == "steam":
            dedup_id = row["id"].split("_")[-1]
        else:
            dedup_id = row["title"].lower().strip()
        key = (row["platform"], dedup_id)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        deduped.append(row)

    return deduped, get_last_updated()


def get_last_updated() -> str | None:
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = 'last_updated'").fetchone()
        return row["value"] if row else None
