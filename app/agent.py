"""Conversation brain for one call.

Two brains share the same tools:
- RulesBrain: offline, deterministic Hindi keyword flow. Default for the demo so the
  video never depends on an LLM's mood or a network hiccup.
- GeminiBrain: free-form understanding with function calling; falls back to RulesBrain.
Every action that has an effect (SMS, order) is confirmed by voice "हाँ" or keypad 1.
"""
import json
import logging
import os

import httpx

from app.tools import location, orders, sms

log = logging.getLogger("agent")

GREETING = "नमस्ते! मैं आपकी फ़ोन सहायक हूँ। आप पास की दुकान, दवा, अस्पताल पूछ सकते हैं, या सामान मँगवा सकते हैं। बताइए?"

KINDS = {
    "pharmacy": ["दवा की दुकान", "मेडिकल", "फार्मेसी", "केमिस्ट", "pharmacy"],
    "hospital": ["अस्पताल", "हॉस्पिटल", "डॉक्टर", "hospital"],
    "grocery": ["किराना", "राशन", "सुपरमार्केट", "दुकान", "grocery"],
    "atm": ["एटीएम", "atm", "बैंक"],
    "police": ["पुलिस", "थाना", "police"],
}
LOOKUP_WORDS = ["पास", "कहाँ", "कहां", "नज़दीक", "नजदीक", "कहाँ है", "where", "near"]
ORDER_WORDS = ["ऑर्डर", "आर्डर", "मँगवा", "मंगवा", "भेज", "चाहिए", "order", "deliver"]
YES = ["हाँ", "हां", "हा", "जी", "ठीक", "कर दो", "कर दीजिए", "yes", "ok", "okay"]
NO = ["नहीं", "नही", "ना", "मत", "no", "cancel"]
BYE = ["धन्यवाद", "शुक्रिया", "बाय", "बस इतना", "bye", "thank"]


def _has(text: str, words) -> bool:
    low = text.lower()
    return any(w in low for w in words)


def _word(text: str, words) -> bool:
    """Whole-word match, so "ना" doesn't fire inside "मँगवाना"."""
    toks = text.lower().replace("।", " ").replace(",", " ").replace(".", " ").replace("?", " ").split()
    joined = " " + " ".join(toks) + " "
    return any(f" {w} " in joined for w in words)


def _kind(text: str):
    for kind, words in KINDS.items():
        if _has(text, words):
            return kind
    return None


class CallState:
    def __init__(self, caller: str):
        self.caller = caller
        self.point = location.locate_caller(caller)
        self.pending = None  # ("sms", body) or ("order", None)
        self.cart = orders.Cart()
        self.history = []
        self.log = []  # (event, detail) for the demo/judges view


class RulesBrain:
    def reply(self, st: CallState, text: str) -> tuple[str, bool]:
        """Return (speech, end_call)."""
        yes, no = _word(text, YES), _word(text, NO)
        if st.pending and (yes or no):
            return self._resolve_pending(st, yes and not no)
        if _has(text, BYE):
            return "धन्यवाद, अपना ध्यान रखिए। नमस्ते!", True

        items = orders.find_items(text)
        kind = _kind(text)
        if _has(text, ORDER_WORDS) or (items and not _has(text, LOOKUP_WORDS)):
            return self._order(st, items)
        if kind or _has(text, LOOKUP_WORDS):
            return self._lookup(st, kind or "landmark")
        return "माफ़ कीजिए, समझ नहीं आया। आप पूछ सकते हैं, पास में दवा की दुकान कहाँ है, या बोलिए, दूध और ब्रेड मँगवाना है।", False

    def _lookup(self, st, kind):
        info = location.describe(st.point, kind)
        st.log.append(("lookup", {"kind": kind, **{k: v for k, v in info.items() if k != "sms"}}))
        if not info["found"]:
            return info["speech"], False
        st.pending = ("sms", info["sms"])
        return info["speech"] + " क्या मैं ये पता आपको SMS कर दूँ? हाँ बोलिए या 1 दबाइए।", False

    def _order(self, st, items):
        for it in items:
            st.cart.add(it)
        if not st.cart.items:
            return "आपको क्या मँगवाना है? जैसे दूध, ब्रेड, अंडे, चावल, दाल, पानी या दवा।", False
        st.pending = ("order", None)
        return (f"आपके ऑर्डर में {st.cart.summary_hi()}, कैश ऑन डिलीवरी। "
                "क्या मैं ऑर्डर कर दूँ? हाँ बोलिए या 1 दबाइए, कुछ और जोड़ना हो तो बताइए।"), False

    def _resolve_pending(self, st, confirmed: bool):
        kind, body = st.pending
        st.pending = None
        if not confirmed:
            if kind == "order":
                st.cart = orders.Cart()
            return "ठीक है, रद्द कर दिया। और कुछ?", False
        if kind == "sms":
            res = sms.send_sms(st.caller, body)
            st.log.append(("sms", res))
            return sms_line(res) + " और कुछ मदद चाहिए?", False
        order = orders.place_order(st.cart, st.point.lat, st.point.lon)
        st.log.append(("order", order))
        res = sms.send_sms(st.caller, f"Order {order['order_id']}: {st.cart.summary_en()}. "
                                      f"ETA ~{order['eta_min']} min. Cash on delivery.")
        st.log.append(("sms", res))
        st.cart = orders.Cart()
        return (f"आपका ऑर्डर हो गया। ऑर्डर नंबर {' '.join(order['order_id'][2:])}। "
                f"लगभग {order['eta_min']} मिनट में पहुँचेगा। {sms_line(res)} और कुछ?"), False


def sms_line(res: dict) -> str:
    """Say only what really happened to the SMS."""
    status = res.get("status")
    if status == "sent":
        return "SMS भेज दिया।"
    if status == "dry_run":
        return "SMS का टेक्स्ट तैयार है, अभी डेमो मोड में भेजा नहीं गया।"
    return "माफ़ कीजिए, SMS नहीं जा पाया।"


GEMINI_SYSTEM = (
    "You are a phone assistant for people on basic feature phones in India. Speak only short, simple Hindi "
    "(Devanagari), 1-2 sentences, no lists, no symbols, no English unless a brand name. You can call tools: "
    "lookup_nearby(kind) for places near the caller, add_to_cart(item, qty), and ask_confirm(action) before "
    "any SMS or order. Never claim an order or SMS happened unless a tool result says so."
)


class GeminiBrain:
    """Uses Gemini to map free speech to the same actions; RulesBrain executes them."""

    def __init__(self):
        self.rules = RulesBrain()
        self.key = os.getenv("GEMINI_API_KEY", "")
        self.model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    def _classify(self, text: str) -> dict:
        prompt = (
            "Classify this Hindi phone request. Reply JSON only: "
            '{"intent":"lookup|order|yes|no|bye|other","kind":"pharmacy|hospital|grocery|atm|police|landmark|null",'
            '"items":["Hindi item names from: ' + ", ".join(orders.CATALOG) + '"]}\nRequest: ' + text
        )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        body = {"systemInstruction": {"parts": [{"text": GEMINI_SYSTEM}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
        r = httpx.post(url, params={"key": self.key}, json=body, timeout=6)
        r.raise_for_status()
        return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])

    def reply(self, st: CallState, text: str):
        if not self.key:
            return self.rules.reply(st, text)
        try:
            c = self._classify(text)
        except Exception as e:  # network/LLM failure must never drop the call
            log.warning("gemini failed, using rules: %s", e)
            return self.rules.reply(st, text)
        intent = c.get("intent")
        if intent in ("yes", "no") and st.pending:
            return self.rules._resolve_pending(st, intent == "yes")
        if intent == "bye":
            return "धन्यवाद, अपना ध्यान रखिए। नमस्ते!", True
        if intent == "order":
            return self.rules._order(st, c.get("items") or orders.find_items(text))
        if intent == "lookup":
            return self.rules._lookup(st, c.get("kind") or "landmark")
        return self.rules.reply(st, text)


def make_brain():
    return GeminiBrain() if os.getenv("BRAIN", "rules") == "gemini" else RulesBrain()
