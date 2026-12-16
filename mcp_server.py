pip install mcp httpx
import os
import httpx
from mcp.server.fastmcp import FastMCP

ASGARD_BASE_URL = os.getenv("ASGARD_BASE_URL", "https://asgard-tgio.onrender.com").rstrip("/")
TIMEOUT_SEC = float(os.getenv("ASGARD_TIMEOUT_SEC", "15.0"))

mcp = FastMCP("Asgard M2M Gateway")


@mcp.tool()
def get_asgard_manifest() -> dict:
    """Fetch Asgard's /.well-known/agent.json manifest, supported chains, and settlement wallets."""
    with httpx.Client(timeout=TIMEOUT_SEC) as client:
        res = client.get(f"{ASGARD_BASE_URL}/.well-known/agent.json")
        res.raise_for_status()
        return res.json()


@mcp.tool()
def verify_onchain_deposit(txid: str, chain: str = "") -> dict:
    """Verify an on-chain transaction (txid) against Asgard's multi-chain oracle (BTC, SOL, ETH, BSV)."""
    payload = {"txid": txid.strip()}
    if chain.strip():
        payload["chain"] = chain.strip().upper()

    with httpx.Client(timeout=TIMEOUT_SEC) as client:
        res = client.post(f"{ASGARD_BASE_URL}/api/v4/oracle/verify-all", json=payload)
        return {
            "status_code": res.status_code,
            "data": res.json(),
        }


@mcp.tool()
def settle_pay_per_call(chain: str, txid: str, min_amount_raw: int = 1) -> dict:
    """Verify and settle a pay-per-call transaction on Asgard using chain, txid, and minimum raw amount."""
    payload = {
        "chain": chain.strip().upper(),
        "txid": txid.strip(),
        "min_amount_raw": int(min_amount_raw),
    }
    with httpx.Client(timeout=TIMEOUT_SEC) as client:
        res = client.post(f"{ASGARD_BASE_URL}/api/v4/agent/pay-per-call", json=payload)
        return {
            "status_code": res.status_code,
            "data": res.json(),
        }


if __name__ == "__main__":
    mcp.run()
