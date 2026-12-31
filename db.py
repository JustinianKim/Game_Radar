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
        cols = {r[1] for r in conn.execute("PRAGMA table_info(deals)")}
        for col, typ in (("rating", "INTEGER"), ("rating_count", "INTEGER"), ("rating_source", "TEXT")):
            if col not in cols:
                conn.execute(f"ALTER TABLE deals ADD COLUMN {col} {typ}")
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
                is_aaa, aaa_reason, updated_at,
                rating, rating_count, rating_source
            ) VALUES (
                :id, :platform, :region, :title, :discount_pct,
                :sale_price, :regular_price, :currency,
                :sale_price_fmt, :regular_price_fmt,
                :image_url, :store_url, :publisher,
                :is_aaa, :aaa_reason, :updated_at,
                :rating, :rating_count, :rating_source
            )
            """,
            [{"rating": None, "rating_count": None, "rating_source": None, **d, "updated_at": now} for d in deals],
        )
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('last_updated', ?)",
            (now,),
        )
        conn.commit()


def load_all_deals() -> list[dict[str, Any]]:
    init_db()
    with get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM deals").fetchall()]


def get_last_updated() -> str | None:
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = 'last_updated'").fetchone()
        return row["value"] if row else None
