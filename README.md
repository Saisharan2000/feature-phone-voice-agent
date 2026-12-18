# Feature-phone voice agent (Hindi)

Call a normal phone number from any basic phone, speak Hindi, and get things done:
- **Lookup:** "पास में दवा की दुकान कहाँ है?" → a spoken answer with the distance and the nearest landmark, then an SMS with the details.
- **Action:** "दूध और ब्रेड मँगवाना है" → the cart is read back with the total, you confirm by voice or by pressing 1, and the order is placed (simulated store) with an SMS confirmation.

A step back to touchless: when the smartphone is dead, a basic feature phone plus an AI agent can still reach services.

## How it works
Phone call → Twilio number → `POST /voice` returns TwiML `<ConversationRelay language="hi-IN">` → Twilio sends the transcribed Hindi text to `WS /relay` → the agent replies with text → Twilio speaks it.

```
app/main.py           TwiML + Conversation Relay WebSocket
app/agent.py          call state, rules brain, optional Gemini brain
app/tools/location.py caller location provider + nearest place (offline sample data)
app/tools/orders.py   simulated store and cart
app/tools/sms.py      SMS summary (dry run by default)
```

## Design choices
- **Confirm before acting:** nothing is sent or ordered without "हाँ" or keypad 1.
- **Rules first, LLM optional:** a fixed Hindi flow keeps the demo fast and reliable; Gemini (`BRAIN=gemini`) handles free speech and falls back to the rules on any error.
- **Keypad works everywhere:** 1 = yes, 2 = no, for noisy calls.

## Run locally
```
pip install -r requirements.txt
cp .env.example .env
python -m pytest -q
uvicorn app.main:app --port 8000 --env-file .env
```
Expose port 8000 (for example with ngrok), set `PUBLIC_HOST`, and point the Twilio number's voice webhook to `https://<PUBLIC_HOST>/voice` (POST).

To have Twilio ring your own phone instead of dialing in, set `CALL_ME_TO` in `.env`, check the settings with `python -m app.call_me --dry-run`, then run `python -m app.call_me`. No call is placed until you run it.

## Limits of this demo
- A voice call does not carry the handset's GPS, so the demo uses a location saved for the caller's number. A telco location API would plug into `locate_caller`.
- Orders go to a simulated store.
- Places come from a small offline sample dataset around Connaught Place, New Delhi.

## License
MIT
