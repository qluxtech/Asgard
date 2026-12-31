import os
import uuid
from typing import Any, Dict, Optional

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from app.ledger import Ledger
from app.security import verify_signature

WEBHOOK_SECRET = os.getenv("ASGARD_WEBHOOK_SECRET", "dev_secret_change_me")
PUBLIC_BASE_URL = os.getenv("ASGARD_PUBLIC_URL", "https://asgard.example.com")
APPROVAL_THRESHOLD_MINOR = int(os.getenv("ASGARD_APPROVAL_THRESHOLD_MINOR", "50000"))

app = FastAPI(title="Asgard M2M Gateway", version="0.1.0")
ledger = Ledger(os.getenv("ASGARD_DB_PATH", "asgard_gateway.db"))


class IntentRequest(BaseModel):
    agent_id: str = Field(..., min_length=1)
    rail: str = Field(..., pattern="^(stripe|aupay|btc|eth|sol|bsv)$")
    amount_minor: int = Field(..., gt=0)
    currency: str = Field(default="JPY", min_length=3, max_length=6)
    idempotency_key: str = Field(..., min_length=8)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class WebhookProof(BaseModel):
    order_id: str
    proof_ref: str


@app.get("/health")
def health() -> Dict[str, Any]:
    return {"status": "ok", "service": "asgard-gateway", "rails": ["stripe", "aupay", "btc", "eth", "sol", "bsv"]}


@app.get("/.well-known/agent.json")
def agent_manifest() -> Dict[str, Any]:
    return {
        "name": "Asgard M2M Payment & Proof Gateway",
        "version": "0.1.0",
        "endpoints": {
            "intents": f"{PUBLIC_BASE_URL}/v1/intents",
            "webhooks": f"{PUBLIC_BASE_URL}/v1/webhooks/settlement",
            "orders": f"{PUBLIC_BASE_URL}/v1/orders",
            "audit": f"{PUBLIC_BASE_URL}/v1/audit",
        },
        "rails": ["stripe", "aupay", "btc", "eth", "sol", "bsv"],
        "idempotency": "required",
        "proof_format": "sha256-hash-chain",
    }


@app.post("/v1/intents")
def create_intent(req: IntentRequest) -> Dict[str, Any]:
    order_id = f"ord_{uuid.uuid4().hex[:16]}"
    order = ledger.create_order(
        order_id=order_id,
        agent_id=req.agent_id,
        rail=req.rail,
        amount_minor=req.amount_minor,
        currency=req.currency,
        idempotency_key=req.idempotency_key,
        metadata=req.metadata,
    )
    requires_approval = req.amount_minor >= APPROVAL_THRESHOLD_MINOR
    return {
        "order": order,
        "requires_human_approval": requires_approval,
        "approval_threshold_minor": APPROVAL_THRESHOLD_MINOR,
    }


@app.post("/v1/webhooks/settlement")
async def settle_webhook(
    request: Request,
    x_asgard_signature: Optional[str] = Header(default=None),
) -> JSONResponse:
    raw = await request.body()
    if not verify_signature(WEBHOOK_SECRET, raw, x_asgard_signature):
        raise HTTPException(status_code=401, detail="invalid signature")

    body = WebhookProof.model_validate_json(raw)
    try:
        res = ledger.settle_order(body.order_id, body.proof_ref)
    except KeyError:
        raise HTTPException(status_code=404, detail="order not found")

    return JSONResponse(
        {
            "order_id": res.order_id,
            "status": res.status,
            "duplicate_ignored": res.duplicate,
            "receipt_hash": res.receipt_hash,
        }
    )


@app.get("/v1/orders")
def orders(limit: int = 50) -> Dict[str, Any]:
    return {"items": ledger.list_orders(limit=min(limit, 200))}


@app.get("/v1/audit")
def audit(limit: int = 50) -> Dict[str, Any]:
    return {"items": ledger.list_audit(limit=min(limit, 200))}


@app.get("/", response_class=HTMLResponse)
def console() -> str:
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>Asgard // M2M Gateway</title>
  <style>
    :root { --bg:#07090d; --card:#0e131b; --line:#1f2a3d; --txt:#e6edf7; --mut:#7e90ab; --acc:#38bdf8; --ok:#22c55e; }
    * { box-sizing:border-box; font-family: ui-monospace, Menlo, Consolas, monospace; }
    body { margin:0; background:var(--bg); color:var(--txt); padding:18px; }
    .top { display:flex; justify-content:space-between; align-items:center; margin-bottom:14px; }
    .grid { display:grid; grid-template-columns: 1.2fr 1fr; gap:12px; }
    @media (max-width: 900px) { .grid { grid-template-columns:1fr; } }
    .card { background:var(--card); border:1px solid var(--line); border-radius:8px; padding:14px; }
    h2 { margin:0 0 10px; font-size:12px; color:var(--mut); letter-spacing:.08em; }
    table { width:100%; border-collapse:collapse; font-size:12px; }
    th, td { border-bottom:1px solid var(--line); padding:7px 6px; text-align:left; }
    .ok { color:var(--ok); }
    button { background:#132033; color:var(--txt); border:1px solid var(--line); border-radius:6px; padding:6px 10px; cursor:pointer; }
  </style>
</head>
<body>
  <div class="top">
    <div><strong>ASGARD</strong> // M2M SETTLEMENT &amp; PROOF GATEWAY</div>
    <button onclick="refreshAll()">SYNC</button>
  </div>
  <div class="grid">
    <div class="card">
      <h2>ORDERS FEED</h2>
      <table><thead><tr><th>ID</th><th>AGENT</th><th>RAIL</th><th>AMOUNT</th><th>STATUS</th></tr></thead><tbody id="orders"></tbody></table>
    </div>
    <div class="card">
      <h2>HASH-CHAIN AUDIT</h2>
      <table><thead><tr><th>SEQ</th><th>EVENT</th><th>HASH</th></tr></thead><tbody id="audit"></tbody></table>
    </div>
  </div>
  <script>
    async function refreshAll() {
      const [oRes, aRes] = await Promise.all([fetch('/v1/orders?limit=25'), fetch('/v1/audit?limit=25')]);
      const o = await oRes.json();
      const a = await aRes.json();
      document.getElementById('orders').innerHTML = (o.items || []).map(x =>
        `<tr><td>${x.id}</td><td>${x.agent_id}</td><td>${x.rail}</td><td>${x.amount_minor} ${x.currency}</td><td class="${x.status==='SETTLED'?'ok':''}">${x.status}</td></tr>`
      ).join('') || '<tr><td colspan="5">no orders</td></tr>';
      document.getElementById('audit').innerHTML = (a.items || []).map(x =>
        `<tr><td>${x.seq}</td><td>${x.event_type}</td><td>${x.chain_hash.slice(0,16)}…</td></tr>`
      ).join('') || '<tr><td colspan="3">no logs</td></tr>';
    }
    refreshAll();
    setInterval(refreshAll, 5000);
  </script>
</body>
</html>"""
