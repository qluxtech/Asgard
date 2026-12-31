import hashlib
import json
import sqlite3
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


SCHEMA_SQL = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    rail TEXT NOT NULL,
    amount_minor INTEGER NOT NULL,
    currency TEXT NOT NULL,
    status TEXT NOT NULL,
    idempotency_key TEXT UNIQUE NOT NULL,
    metadata_json TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    settled_at INTEGER
);

CREATE TABLE IF NOT EXISTS audit_logs (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    order_id TEXT,
    payload_hash TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    chain_hash TEXT NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_keys (
    key_hash TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    daily_limit_minor INTEGER NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    created_at INTEGER NOT NULL
);
"""


@dataclass
class SettlementResult:
    order_id: str
    status: str
    duplicate: bool
    receipt_hash: str


class Ledger:
    def __init__(self, db_path: str = "asgard_gateway.db") -> None:
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def _latest_chain_hash(self, conn: sqlite3.Connection) -> str:
        row = conn.execute(
            "SELECT chain_hash FROM audit_logs ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        return row["chain_hash"] if row else "GENESIS"

    def append_audit(
        self, conn: sqlite3.Connection, event_type: str, order_id: Optional[str], payload: Dict[str, Any]
    ) -> str:
        now = int(time.time())
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        payload_hash = hashlib.sha256(canonical).hexdigest()
        prev_hash = self._latest_chain_hash(conn)
        chain_hash = hashlib.sha256(
            f"{prev_hash}:{event_type}:{order_id or ''}:{payload_hash}:{now}".encode("utf-8")
        ).hexdigest()
        conn.execute(
            """
            INSERT INTO audit_logs (event_type, order_id, payload_hash, prev_hash, chain_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (event_type, order_id, payload_hash, prev_hash, chain_hash, now),
        )
        return chain_hash

    def create_order(
        self,
        order_id: str,
        agent_id: str,
        rail: str,
        amount_minor: int,
        currency: str,
        idempotency_key: str,
        metadata: Dict[str, Any],
    ) -> Dict[str, Any]:
        now = int(time.time())
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM orders WHERE idempotency_key = ?", (idempotency_key,)
            ).fetchone()
            if existing:
                return dict(existing)

            conn.execute(
                """
                INSERT INTO orders
                (id, agent_id, rail, amount_minor, currency, status, idempotency_key, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, 'PENDING', ?, ?, ?)
                """,
                (
                    order_id,
                    agent_id,
                    rail,
                    amount_minor,
                    currency.upper(),
                    idempotency_key,
                    json.dumps(metadata, ensure_ascii=False),
                    now,
                ),
            )
            self.append_audit(
                conn,
                "ORDER_CREATED",
                order_id,
                {"agent_id": agent_id, "rail": rail, "amount_minor": amount_minor, "currency": currency},
            )
            row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
            return dict(row)

    def settle_order(self, order_id: str, proof_ref: str) -> SettlementResult:
        now = int(time.time())
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
            if not row:
                raise KeyError(f"order not found: {order_id}")

            if row["status"] == "SETTLED":
                latest = conn.execute(
                    "SELECT chain_hash FROM audit_logs WHERE order_id = ? ORDER BY seq DESC LIMIT 1",
                    (order_id,),
                ).fetchone()
                return SettlementResult(
                    order_id=order_id,
                    status="SETTLED",
                    duplicate=True,
                    receipt_hash=latest["chain_hash"] if latest else "",
                )

            conn.execute(
                "UPDATE orders SET status = 'SETTLED', settled_at = ? WHERE id = ?",
                (now, order_id),
            )
            chain_hash = self.append_audit(
                conn,
                "ORDER_SETTLED",
                order_id,
                {"proof_ref": proof_ref, "amount_minor": row["amount_minor"], "currency": row["currency"]},
            )
            return SettlementResult(
                order_id=order_id,
                status="SETTLED",
                duplicate=False,
                receipt_hash=chain_hash,
            )

    def list_orders(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM orders ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def list_audit(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_logs ORDER BY seq DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]
