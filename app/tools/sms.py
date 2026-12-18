"""Send the SMS summary. Dry-run by default so nothing is sent or charged."""
import logging
import os

import httpx

log = logging.getLogger("sms")
SENT = []  # dry-run outbox, used by tests and the demo log


def send_sms(to: str, body: str) -> dict:
    if os.getenv("SMS_DRY_RUN", "1") == "1" or not os.getenv("TWILIO_ACCOUNT_SID"):
        SENT.append({"to": to, "body": body})
        log.info("SMS (dry run) to %s: %s", to, body)
        return {"status": "dry_run"}
    sid, token = os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"]
    r = httpx.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                   data={"To": to, "From": os.environ["TWILIO_FROM_NUMBER"], "Body": body},
                   auth=(sid, token), timeout=10)
    return {"status": "sent" if r.status_code < 300 else "error", "code": r.status_code}
