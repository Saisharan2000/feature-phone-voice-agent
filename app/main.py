"""Twilio ConversationRelay server.

POST /voice  -> TwiML that connects the call to our WebSocket in Hindi (hi-IN).
WS   /relay  -> ConversationRelay messages: setup, prompt, dtmf, interrupt, error.
"""
import json
import logging
import os
from xml.sax.saxutils import quoteattr

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response

from app.agent import GREETING, CallState, make_brain

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("relay")
app = FastAPI(title="Feature-phone voice agent")
CALLS = {}  # callSid -> CallState log, for the demo dashboard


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
    return {sid: st.log for sid, st in CALLS.items()}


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
