"""Screen passwords through HIBP's SHA-1 range endpoint."""
import hashlib
import re

import httpx
from fastapi import HTTPException


def breached_password_count(password: str, *, get=None) -> int:
    digest = hashlib.sha1(password.encode("utf-8")).hexdigest().upper()
    prefix, suffix = digest[:5], digest[5:]
    get = get or httpx.get
    try:
        response = get(
            f"https://api.pwnedpasswords.com/range/{prefix}",
            headers={"Add-Padding": "true", "User-Agent": "TrustLeaf"},
            timeout=4.0,
        )
        response.raise_for_status()
    except (httpx.HTTPError, OSError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Password screening is temporarily unavailable. Please try again.",
        ) from exc

    for line in response.text.splitlines():
        candidate, separator, count = line.partition(":")
        if separator and re.fullmatch(r"[A-F0-9]{35}", candidate.strip().upper()):
            if candidate.strip().upper() == suffix:
                try:
                    return int(count.strip())
                except ValueError:
                    raise HTTPException(status_code=503, detail="Password screening returned an invalid response.")
    return 0


def require_unbreached_password(password: str):
    if breached_password_count(password):
        raise HTTPException(
            status_code=422,
            detail="Choose a password that has not appeared in known data breaches.",
        )
