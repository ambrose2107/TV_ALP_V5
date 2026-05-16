import sqlite3
import json
from datetime import datetime
from core.config import Config

def get_conn():
    conn = sqlite3.connect(Config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_conn()
    c = conn.cursor()
    c.executescript("""
        CREATE TABLE IF NOT EXISTS trades (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp   TEXT    NOT NULL,
            symbol      TEXT    NOT NULL,
            action      TEXT    NOT NULL,
            quantity    REAL    NOT NULL,
            order_type  TEXT    DEFAULT 'market',
            price       REAL,
            status      TEXT,
            order_id    TEXT,
            pnl         REAL    DEFAULT 0,
            notes       TEXT
        );

        CREATE TABLE IF NOT EXISTS webhook_log (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp   TEXT    NOT NULL,
            payload     TEXT    NOT NULL,
            status      TEXT    NOT NULL,
            message     TEXT
        );

        CREATE TABLE IF NOT EXISTS research_cache (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            cache_key   TEXT    UNIQUE NOT NULL,
            data        TEXT    NOT NULL,
            updated_at  TEXT    NOT NULL
        );

        CREATE TABLE IF NOT EXISTS daily_pnl (
            date        TEXT    PRIMARY KEY,
            realized    REAL    DEFAULT 0,
            unrealized  REAL    DEFAULT 0
        );
    """)
    conn.commit()
    conn.close()

# ── Trades ────────────────────────────────────────────────────────────────────

def log_trade(symbol, action, quantity, order_type="market", price=None,
              status="pending", order_id=None, notes=None):
    conn = get_conn()
    conn.execute(
        """INSERT INTO trades (timestamp,symbol,action,quantity,order_type,price,status,order_id,notes)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (datetime.utcnow().isoformat(), symbol, action, quantity,
         order_type, price, status, order_id, notes)
    )
    conn.commit()
    conn.close()

def get_trades(limit=50):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM trades ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_today_pnl():
    today = datetime.utcnow().date().isoformat()
    conn = get_conn()
    row = conn.execute(
        "SELECT COALESCE(SUM(pnl),0) as total FROM trades WHERE date(timestamp)=?",
        (today,)
    ).fetchone()
    conn.close()
    return row["total"] if row else 0

# ── Webhook log ───────────────────────────────────────────────────────────────

def log_webhook(payload, status, message=""):
    conn = get_conn()
    conn.execute(
        "INSERT INTO webhook_log (timestamp,payload,status,message) VALUES (?,?,?,?)",
        (datetime.utcnow().isoformat(), json.dumps(payload), status, message)
    )
    conn.commit()
    conn.close()

def get_webhook_log(limit=20):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM webhook_log ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

# ── Research cache ────────────────────────────────────────────────────────────

def cache_set(key, data: dict, ttl_minutes=60):
    conn = get_conn()
    conn.execute(
        """INSERT INTO research_cache (cache_key,data,updated_at)
           VALUES (?,?,?)
           ON CONFLICT(cache_key) DO UPDATE SET data=excluded.data, updated_at=excluded.updated_at""",
        (key, json.dumps(data), datetime.utcnow().isoformat())
    )
    conn.commit()
    conn.close()

def cache_get(key, ttl_minutes=60):
    conn = get_conn()
    row = conn.execute(
        "SELECT data, updated_at FROM research_cache WHERE cache_key=?", (key,)
    ).fetchone()
    conn.close()
    if not row:
        return None
    from datetime import timezone, timedelta
    updated = datetime.fromisoformat(row["updated_at"])
    if datetime.utcnow() - updated > timedelta(minutes=ttl_minutes):
        return None
    return json.loads(row["data"])
