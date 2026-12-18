"""Outbound "call me": Twilio rings one fixed phone and runs the same /voice flow.

Places a call only when someone runs `python -m app.call_me`. The number it rings
comes only from CALL_ME_TO in the private .env, never from a request.
"""
import os

import httpx


def call_me(dry_run: bool = False) -> dict:
    return call_number(os.getenv("CALL_ME_TO", "").strip(), dry_run)


def call_number(to: str, dry_run: bool = False) -> dict:
    """Ring `to` from the Twilio number and run the /voice flow on answer."""
    host = os.getenv("PUBLIC_HOST", "").strip()
    sid, token = os.getenv("TWILIO_ACCOUNT_SID", ""), os.getenv("TWILIO_AUTH_TOKEN", "")
    frm = os.getenv("TWILIO_FROM_NUMBER", "")
    missing = [k for k, v in {"to": to, "PUBLIC_HOST": host, "TWILIO_ACCOUNT_SID": sid,
                              "TWILIO_AUTH_TOKEN": token, "TWILIO_FROM_NUMBER": frm}.items() if not v]
    if missing:
        return {"status": "missing", "missing": missing}
    data = {"To": to, "From": frm, "Url": f"https://{host}/voice", "Method": "POST"}
    if dry_run:
        return {"status": "dry_run", "request": {k: data[k] for k in ("To", "From", "Url")}}
    r = httpx.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json",
                   data=data, auth=(sid, token), timeout=15)
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code < 300:
        return {"status": "calling", "call_sid": body.get("sid")}
    return {"status": "error", "code": r.status_code, "message": body.get("message", r.text[:200])}
