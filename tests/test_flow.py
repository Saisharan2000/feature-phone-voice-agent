import json

from fastapi.testclient import TestClient

from app.main import app
from app.tools import sms

client = TestClient(app)


def talk(ws, text):
    ws.send_text(json.dumps({"type": "prompt", "voicePrompt": text, "last": True}))
    return json.loads(ws.receive_text())["token"]


def test_twiml_is_hindi_relay():
    r = client.post("/voice", headers={"host": "demo.example"})
    assert 'language="hi-IN"' in r.text and "wss://demo.example/relay" in r.text


def test_lookup_then_sms():
    sms.SENT.clear()
    with client.websocket_connect("/relay") as ws:
        ws.send_text(json.dumps({"type": "setup", "callSid": "CA1", "from": "+919000000000"}))
        out = talk(ws, "पास में दवा की दुकान कहाँ है")
        assert "शर्मा मेडिकल स्टोर" in out and "SMS" in out
        assert "रास्ता" in out and "बाईं ओर" in out  # spoken, person-style directions
        out = talk(ws, "हाँ")
        assert "डेमो मोड" in out and "भेज दिया" not in out  # never claims a dry-run SMS was sent
    body = sms.SENT[-1]["body"]
    assert "Sharma Medical" in body and "2nd shop on left" in body and len(body) <= 160


def test_order_with_keypad_confirm():
    sms.SENT.clear()
    with client.websocket_connect("/relay") as ws:
        ws.send_text(json.dumps({"type": "setup", "callSid": "CA2", "from": "+919000000001"}))
        out = talk(ws, "मुझे दूध और ब्रेड मँगवाना है")
        assert "75 रुपये" in out
        ws.send_text(json.dumps({"type": "dtmf", "digit": "1"}))
        out = json.loads(ws.receive_text())["token"]
        assert "ऑर्डर हो गया" in out
    assert sms.SENT[-1]["body"].startswith("Order FP") and len(sms.SENT[-1]["body"]) <= 160


def test_decline_cancels():
    with client.websocket_connect("/relay") as ws:
        ws.send_text(json.dumps({"type": "setup", "callSid": "CA3", "from": "x"}))
        talk(ws, "अंडे ऑर्डर करो")
        assert "रद्द" in talk(ws, "नहीं")


def test_adding_items_while_order_pending():
    with client.websocket_connect("/relay") as ws:
        ws.send_text(json.dumps({"type": "setup", "callSid": "CA4", "from": "y"}))
        talk(ws, "दूध मँगवाना है")
        out = talk(ws, "दाल भी मँगवाना है")
        assert "दाल" in out and "रद्द" not in out


def test_call_me_needs_config_and_dry_run(monkeypatch):
    from app.tools.outbound import call_me
    for k in ("CALL_ME_TO", "PUBLIC_HOST", "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM_NUMBER"):
        monkeypatch.delenv(k, raising=False)
    assert call_me()["status"] == "missing"
    monkeypatch.setenv("CALL_ME_TO", "+910000000000")
    monkeypatch.setenv("PUBLIC_HOST", "x.ngrok-free.app")
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "ACtest")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "t")
    monkeypatch.setenv("TWILIO_FROM_NUMBER", "+10000000000")
    r = call_me(dry_run=True)
    assert r["status"] == "dry_run" and r["request"]["Url"] == "https://x.ngrok-free.app/voice"


def test_outbound_setup_uses_to_number():
    from fastapi.testclient import TestClient
    from app.main import app, CALLS
    with TestClient(app).websocket_connect("/relay") as ws:
        ws.send_text(json.dumps({"type": "setup", "callSid": "OUT1", "from": "+10000000000",
                                 "to": "+910000000001", "direction": "outbound-api"}))
        ws.send_text(json.dumps({"type": "prompt", "voicePrompt": "धन्यवाद", "last": True}))
        ws.receive_text()
    assert CALLS["OUT1"].caller == "+910000000001"


def test_every_place_sms_fits_one_segment():
    from app.tools import location
    for p in location.PLACES:
        body = location.directions_sms(p, 1000)
        assert len(body) <= 160 and body.isascii(), p.name_en
