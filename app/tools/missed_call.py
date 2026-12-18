"""Missed-call trigger: a caller gives a missed call to a gateway phone, we call them back.

The gateway (an Android phone with an Indian SIM running MacroDroid) POSTs the caller's
number here. The caller pays nothing: they never answer-connect, and the callback is ours.
Guards: shared secret, Indian mobile numbers only, an allow-list (the gateway may be a
personal phone, so its everyday missed calls must never trigger callbacks), one callback per number per cooldown,
and a daily cap so a leak can't drain the Twilio credit.
"""
import hmac
import os
import re
import time

_last = {}   # number -> last callback time
_day = {"date": "", "count": 0}


def normalise_in(raw: str):
    """Return +91XXXXXXXXXX for an Indian mobile number, else None."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10 and digits[0] in "6789":
        return "+91" + digits
    return None


def secret_ok(given: str) -> bool:
    want = os.getenv("MISSED_CALL_SECRET", "")
    return bool(want) and hmac.compare_digest(given or "", want)


def allowed(number: str) -> bool:
    """Only numbers on MISSED_CALL_ALLOWLIST get a callback. Empty list = nobody.
    "*" allows any Indian mobile (only for a dedicated gateway phone, never a personal one)."""
    raw = os.getenv("MISSED_CALL_ALLOWLIST", "")
    items = [x.strip() for x in raw.split(",") if x.strip()]
    if "*" in items:
        return True
    return number in {normalise_in(x) for x in items}


def check_limits(number: str, now: float = None):
    """Return None if a callback may go now, else a reason string."""
    now = time.time() if now is None else now
    cooldown = int(os.getenv("MISSED_CALL_COOLDOWN_S", "120"))
    cap = int(os.getenv("MISSED_CALL_DAILY_CAP", "20"))
    today = time.strftime("%Y-%m-%d", time.gmtime(now))
    if _day["date"] != today:
        _day.update(date=today, count=0)
    if now - _last.get(number, 0) < cooldown:
        return "cooldown"
    if _day["count"] >= cap:
        return "daily_cap"
    _last[number] = now
    _day["count"] += 1
    return None


def reset():
    _last.clear()
    _day.update(date="", count=0)
