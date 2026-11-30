import hashlib
import hmac
import json
import time
from typing import Optional
from urllib.parse import parse_qsl


def validate_init_data(init_data: str, token: str, max_age: int = 86400) -> Optional[dict]:
    """Telegram Mini App initData imzosini tekshiradi. To'g'ri bo'lsa user dict qaytaradi."""
    if not init_data:
        return None
    parsed = dict(parse_qsl(init_data, keep_blank_values=True))
    received = parsed.pop("hash", None)
    if not received:
        return None
    check = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, received):
        return None
    try:
        if time.time() - int(parsed.get("auth_date", "0")) > max_age:
            return None
        return json.loads(parsed["user"])
    except (ValueError, KeyError):
        return None
