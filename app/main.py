"""Twilio ConversationRelay server.

POST /voice  -> TwiML that connects the call to our WebSocket in Hindi (hi-IN).
WS   /relay  -> ConversationRelay messages: setup, prompt, dtmf, interrupt, error.
"""
import asyncio
import json
import logging
import os
import time
from xml.sax.saxutils import quoteattr

from fastapi import FastAPI, Header, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, Response

from app.agent import GREETING, CallState, make_brain
from app.tools import missed_call, outbound

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("relay")
app = FastAPI(title="Feature-phone voice agent")
CALLS = {}  # callSid -> CallState log, for the demo dashboard
MISSED = []  # missed-call trigger events, shown under /calls


def twiml(host: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?><Response><Connect>'
        f'<ConversationRelay url={quoteattr(f"wss://{host}/relay")} language="hi-IN" '
        'ttsProvider="ElevenLabs" transcriptionProvider="Deepgram" interruptible="any" '
        f'dtmfDetection="true" welcomeGreeting={quoteattr(GREETING)} />'
        "</Connect></Response>"
    )


@app.post("/voice")
async def voice(request: Request):
    host = os.getenv("PUBLIC_HOST") or request.headers.get("host", "localhost")
    return Response(twiml(host), media_type="application/xml")


@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/calls")
async def calls():
    out = {sid: st.log for sid, st in CALLS.items()}
    out["missed_calls"] = MISSED[-20:]
    return out


@app.post("/missed-call")
async def missed(request: Request, x_missed_call_secret: str = Header(default="")):
    """Gateway phone reports a missed call; we ring the caller back for free."""
    if not missed_call.secret_ok(x_missed_call_secret):
        return JSONResponse({"status": "forbidden"}, status_code=403)
    try:
        data = await request.json()
    except ValueError:
        data = dict(await request.form())
    number = missed_call.normalise_in(str(data.get("from", "")))
    # /calls is reachable through the tunnel, so only the last 4 digits are shown.
    event = {"at": time.strftime("%H:%M:%S"), "from": ("+91******" + number[-4:]) if number else "invalid"}
    if not number:
        event["status"] = "invalid_number"
        MISSED.append(event)
        return JSONResponse(event, status_code=400)
    if not missed_call.allowed(number):
        event["status"] = "ignored_not_on_allowlist"
        MISSED.append(event)
        return JSONResponse({"status": "ignored"}, status_code=200)
    reason = missed_call.check_limits(number)
    if reason:
        event["status"] = reason
        MISSED.append(event)
        return JSONResponse(event, status_code=429)
    res = await asyncio.to_thread(outbound.call_number, number)
    event.update(status=res.get("status"), detail=res.get("message") or res.get("call_sid"))
    MISSED.append(event)
    log.info("missed call from %s -> callback %s", number, res.get("status"))
    return JSONResponse(event, status_code=202 if res.get("status") == "calling" else 502)


async def say(ws: WebSocket, text: str):
    await ws.send_text(json.dumps({"type": "text", "token": text, "last": True}))


@app.websocket("/relay")
async def relay(ws: WebSocket):
    await ws.accept()
    brain, st = make_brain(), None
    try:
        while True:
            msg = json.loads(await ws.receive_text())
            kind = msg.get("type")
            if kind == "setup":
                # On an outbound "call me" call the person is the "to" side.
                outbound = str(msg.get("direction", "")).startswith("outbound")
                st = CallState(msg.get("to" if outbound else "from", "unknown"))
                CALLS[msg.get("callSid", "local")] = st
                log.info("call from %s at %s", st.caller, st.point)
            elif kind == "prompt" and st is not None:
                if msg.get("last") is False:
                    continue
                text = msg.get("voicePrompt", "")
                st.history.append(("user", text))
                speech, end = brain.reply(st, text)
                st.history.append(("agent", speech))
                await say(ws, speech)
                if end:
                    await ws.send_text(json.dumps({"type": "end"}))
            elif kind == "dtmf" and st is not None:
                digit = msg.get("digit")
                mapped = {"1": "हाँ", "2": "नहीं"}.get(digit)
                if mapped:
                    speech, end = brain.reply(st, mapped)
                    await say(ws, speech)
            elif kind == "error":
                log.error("relay error: %s", msg)
    except WebSocketDisconnect:
        log.info("call ended")
