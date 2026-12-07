import urllib.request
import json as _json
from fastapi import Body

@app.post("/api/v1/wallet/generate")
async def generate_wallet(payload: dict = Body(default={})):
    net = str(payload.get("network") or bsv_adapter.config.network or "mainnet").lower()
    if not HAS_BSV_SDK:
        return JSONResponse({"ok": False, "error": "bsv-sdk is not installed"}, status_code=400)
    try:
        from bsv import PrivateKey
        priv = PrivateKey()
        wif = priv.wif()
        # bsv-sdk のバージョン差異を吸収してアドレス取得
        addr = priv.address() if callable(getattr(priv, "address", None)) else priv.public_key().address()
        return {
            "ok": True,
            "network": net,
            "wif": wif,
            "address": addr,
            "warning": "デモ用ワンタイム鍵です。本番資金を入れる際は必ず控えてください。"
        }
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)

@app.get("/api/v1/utxos/{address}")
async def fetch_address_utxos(address: str, network: str = "mainnet"):
    base = "https://api.whatsonchain.com/v1/bsv/main" if network == "mainnet" else "https://api.whatsonchain.com/v1/bsv/test"
    url = f"{base}/address/{address}/unspent"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Asgard-BSV-Node/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = _json.loads(resp.read().decode("utf-8"))
        utxos = [
            {
                "txid": item.get("tx_hash"),
                "vout": int(item.get("tx_pos", 0)),
                "satoshis": int(item.get("value", 0)),
                "address": address,
            }
            for item in data if int(item.get("value", 0)) > 0
        ]
        return {"ok": True, "address": address, "network": network, "utxos": utxos}
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e), "utxos": []}, status_code=502)

