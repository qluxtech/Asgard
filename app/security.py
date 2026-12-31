import hashlib
import hmac
import secrets
from typing import Optional


def sign_payload(secret: str, raw_body: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def verify_signature(secret: str, raw_body: bytes, signature: Optional[str]) -> bool:
    if not secret or not signature:
        return False
    expected = sign_payload(secret, raw_body)
    provided = signature.removeprefix("sha256=").strip()
    return hmac.compare_digest(expected, provided)


def issue_agent_key(prefix: str = "asg_live") -> str:
    return f"{prefix}_{secrets.token_urlsafe(24)}"
