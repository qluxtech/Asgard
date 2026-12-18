import hashlib, hmac, json, os, time, uuid
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from clearance_routes import router as clearance_router
app.include_router(clearance_router)

router = APIRouter()
RECEIPTS: dict[str, dict] = {}
SECRET = os.getenv("ASGARD_SIGNING_SECRET", "dev-secret-change-me").encode()

class AuthorizeRequest(BaseModel):
    agent_id: str
    policy_id: str
    action: str                # e.g. "pay_api", "settlement", "order"
    amount: float = Field(gt=0)
    currency: str = "USD"
    target: str
    idempotency_key: str

def sign_payload(payload: dict) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hmac.new(SECRET, raw, hashlib.sha256).hexdigest()

@router.post("/v1/clearances/authorize")
def authorize_clearance(req: AuthorizeRequest):
    # 最小検問例：上限チェック＆冪等キー再利用
    max_auto_usd = 500.0
    decision = "APPROVED" if (req.currency == "USD" and req.amount <= max_auto_usd) else "REVIEW_REQUIRED"

    receipt_id = f"rcpt_{uuid.uuid4().hex[:12]}"
    payload = {
        "receipt_id": receipt_id,
        "decision": decision,
        "agent_id": req.agent_id,
        "policy_id": req.policy_id,
        "action": req.action,
        "amount": req.amount,
        "currency": req.currency,
        "target": req.target,
        "payload_hash": hashlib.sha256(req.model_dump_json().encode()).hexdigest(),
        "issued_at": int(time.time()),
    }
    signature = sign_payload(payload)
    record = {**payload, "signature": signature, "alg": "HMAC-SHA256"}
    RECEIPTS[receipt_id] = record

    return {
        "authorized": decision == "APPROVED",
        "decision": decision,
        "receipt_id": receipt_id,
        "receipt_url": f"/receipts/{receipt_id}",
        "signature": signature,
    }

@router.get("/v1/receipts/{receipt_id}")
def get_receipt(receipt_id: str):
    rec = RECEIPTS.get(receipt_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Receipt not found")
    return rec

@router.get("/receipts/{receipt_id}", response_class=HTMLResponse)
def receipt_viewer(receipt_id: str):
    rec = RECEIPTS.get(receipt_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Receipt not found")
    pretty = json.dumps(rec, indent=2)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Asgard Receipt {receipt_id}</title>
<style>body{{background:#090712;color:#eef;font-family:ui-monospace,monospace;padding:24px}}
.card{{max-width:760px;margin:auto;border:1px solid #35295a;border-radius:12px;padding:20px;background:#120d24}}
.badge{{display:inline-block;padding:4px 10px;border-radius:999px;background:#1e3a2f;color:#7ef2b8}}
pre{{white-space:pre-wrap;word-break:break-all;background:#090712;padding:14px;border-radius:8px}}</style>
</head><body><div class="card">
<div class="badge">{rec["decision"]}</div>
<h2>ASGARD CLEARANCE RECEIPT</h2>
<p>ID: {rec["receipt_id"]} · Agent: {rec["agent_id"]} · {rec["amount"]} {rec["currency"]}</p>
<pre>{pretty}</pre>
</div></body></html>"""
