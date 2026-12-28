"""Czech Post and its Balíkovna points."""
import re
import urllib.parse

import kit


class Service(kit.Parcels):
    name = "Balíkovna"
    COLORS = ("#ffcf24", "#002776")
    URL = "https://b2c.cpost.cz/services/ParcelHistory/getDataAsJson?"
    PAGE = "https://www.balikovna.cz/en/trace-package/-/balik/"
    NUMBER = r"[A-Z]{2}\d{10}[A-Z]|[A-Z]{2}\d{9}[A-Z]{2}"
    CODES = {code: stage for stage, codes in {
        "registered": "-M -L",
        "transit": "21 01 A1 -F -I -B -K 5K -E I2 75 C1 C5 D8 -C EZ FB F1 G1 51 8D 8T 8U 8Z 8O 8Q",
        "out": "53", "pickup": "81 82 P2 G3", "delivered": "91 I1", "returned": "9V",
        "attention": "95 96 97 98 9B 9E P3 13 8E"}.items() for code in codes.split()}

    @classmethod
    def look_up(cls, number):
        answer = kit.request_json(cls.URL + urllib.parse.urlencode(
            {"idParcel": number, "language": "cz" if kit.language() == "cs" else "en"}), cls.HEADERS)
        answer = next((a for a in answer if kit.dig(a, "id") == number), None) if isinstance(answer, list) else None
        states = kit.dig(answer, "states", "state")
        if not isinstance(states, list):
            raise kit.ServiceError("unexpected tracking answer")
        if any(kit.dig(s, "id") in ("-3", "-4") for s in states):
            raise kit.NotFound("unknown parcel")
        return answer

    @classmethod
    def parse(cls, answer):
        states = sorted((s for s in answer["states"]["state"] if isinstance(s, dict) and s.get("id") != "-1"),
                        key=lambda s: kit.day(s.get("date")))
        known = [s for s in states if s.get("id") in cls.CODES]
        last = known[-1] if known else {}
        stage = cls.CODES.get(last.get("id"), "unknown")
        about = kit.dig(answer, "attributes") or {}
        weight = about.get("weight")
        hour = lambda v: v if isinstance(v, str) and re.fullmatch(r"\d\d?:\d\d", v) else ""
        history = [{"date": kit.day(s.get("date")), "text": kit.clean(s.get("text"), 160), "place": kit.clean(s.get("postoffice"), 60)}
                   for s in states if s.get("id") not in ("42", "43")]      # messages to the recipient
        return {
            "stage": stage, "changed": kit.day(last.get("date")), "place": kit.clean(last.get("postoffice"), 60),
            "history": [h for h in history if h["text"]][-12:],
            "until": kit.day(about.get("ulozeniDo")) if stage == "pickup" else "",
            "expected": {"date": kit.day(about.get("dorucovaniDate")), "from": hour(about.get("dorucovaniOd")),
                         "to": hour(about.get("dorucovaniDo"))},
            "grams": round(weight * 1000) if isinstance(weight, (int, float)) and 0 < weight < 1000 else 0}
