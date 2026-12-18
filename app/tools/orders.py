"""Mock grocery/food store. No real orders are placed; a real partner API plugs in here."""
import itertools
from dataclasses import dataclass, field

CATALOG = {
    "दूध": ("Milk 500ml", 30),
    "ब्रेड": ("Bread", 45),
    "अंडे": ("Eggs (6)", 48),
    "चावल": ("Rice 1kg", 70),
    "दाल": ("Toor dal 500g", 85),
    "पानी": ("Water 1L", 20),
    "बिस्कुट": ("Biscuits", 30),
    "दवा": ("Paracetamol strip", 35),
    "खिचड़ी": ("Khichdi meal", 120),
}
ALIASES = {"milk": "दूध", "bread": "ब्रेड", "egg": "अंडे", "eggs": "अंडे", "rice": "चावल", "dal": "दाल",
           "water": "पानी", "biscuit": "बिस्कुट", "medicine": "दवा", "khichdi": "खिचड़ी",
           "दूद": "दूध", "अंडा": "अंडे", "बिस्किट": "बिस्कुट"}

_ids = itertools.count(1001)


@dataclass
class Cart:
    items: dict = field(default_factory=dict)  # hindi name -> qty

    def add(self, name: str, qty: int = 1) -> bool:
        key = ALIASES.get(name.lower(), name)
        if key not in CATALOG:
            return False
        self.items[key] = self.items.get(key, 0) + max(1, qty)
        return True

    def total(self) -> int:
        return sum(CATALOG[k][1] * q for k, q in self.items.items())

    def summary_hi(self) -> str:
        parts = [f"{q} {k}" for k, q in self.items.items()]
        return ", ".join(parts) + f", कुल {self.total()} रुपये"


    def summary_en(self) -> str:
        parts = [f"{q}x {CATALOG[k][0]}" for k, q in self.items.items()]
        return ", ".join(parts) + f", total Rs {self.total()}"


def find_items(text: str):
    """Pick catalog items mentioned in an utterance."""
    found = []
    low = text.lower()
    for word in list(CATALOG) + list(ALIASES):
        if word in low:
            key = ALIASES.get(word, word)
            if key not in found:
                found.append(key)
    return found


def place_order(cart: Cart, lat: float, lon: float) -> dict:
    order_id = f"FP{next(_ids)}"
    return {"order_id": order_id, "total": cart.total(), "eta_min": 30, "items": dict(cart.items),
            "deliver_to": [round(lat, 5), round(lon, 5)], "payment": "cash_on_delivery"}
