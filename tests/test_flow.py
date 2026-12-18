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
        out = talk(ws, "हाँ")
        assert "भेज दिया" in out
    assert sms.SENT and "Sharma Medical" in sms.SENT[-1]["body"]


def test_order_with_keypad_confirm():
    sms.SENT.clear()
    with client.websocket_connect("/relay") as ws:
        ws.send_text(json.dumps({"type": "setup", "callSid": "CA2", "from": "+919000000001"}))
        out = talk(ws, "मुझे दूध और ब्रेड मँगवाना है")
        assert "75 रुपये" in out
        ws.send_text(json.dumps({"type": "dtmf", "digit": "1"}))
        out = json.loads(ws.receive_text())["token"]
        assert "ऑर्डर हो गया" in out
    assert "ऑर्डर FP" in sms.SENT[-1]["body"]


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
