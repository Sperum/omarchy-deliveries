"""Zásilkovna, called Packeta outside Czechia."""
import html
import re

import kit


class Service(kit.Parcels):
    """The answer also names the recipient; that part is never read."""
    name = "Zásilkovna"
    COLORS = ("#ff5745", "#ba1b02")
    URL = "https://tracking.packeta.com/api/getPacketById/"
    PAGE = "https://tracking.packeta.com/en/"
    NUMBER = r"Z\d{10}"
    WRITTEN = r"Z ?\d{3} ?\d{4} ?\d{3}"
    ALONE = r"[1-9]\d{9}"
    LANGUAGES = "bg cs da de el en es et fi fr hr hu it lt lv pl pt ro ru sk sl sv uk".split()
    CODES = {"997": "registered", "1": "registered", "31": "transit", "2": "pickup", "996": "pickup",
             "3": "delivered", "5": "returned", **dict.fromkeys("4 20 21 22 24 33 998".split(), "attention")}

    @classmethod
    def number(cls, written):
        return "Z" + re.sub(r"\D", "", written)

    @classmethod
    def look_up(cls, number):
        spoken = kit.language()
        answer = kit.request_json(f"{cls.URL}{number}/{spoken if spoken in cls.LANGUAGES else 'en'}", cls.HEADERS, method="POST")
        if kit.dig(answer, "error") == "notFound":
            raise kit.NotFound("unknown parcel")
        item = kit.dig(answer, "item")
        if str(kit.dig(item, "barcode")).lstrip("Z") != number[1:]:
            raise kit.ServiceError("unexpected tracking answer")
        return item

    @classmethod
    def parse(cls, item):
        stage = cls.CODES.get(str(item.get("packetStatusId")), "unknown")
        details = item.get("trackingDetails")
        history = sorted(({"date": kit.day(e.get("time")), "at": str(e.get("time")), "place": "",
                           "text": kit.clean(html.unescape(re.sub(r"<[^>]*>", "", str(e.get("text") or "")[:4000])), 200)}
                          for e in (details if isinstance(details, list) else []) if isinstance(e, dict)),
                         key=lambda e: e["at"])
        history = [{k: e[k] for k in ("date", "text", "place")} for e in history if e["text"]][-12:]
        return {
            "stage": stage, "title": kit.clean(item.get("sender"), 40), "history": history,
            "note": kit.clean(item.get("packetStatus"), 80) if stage in ("unknown", "attention") else "",
            "changed": history[-1]["date"] if history else "",
            "place": kit.clean(item.get("branchAddress"), 80) if stage == "pickup" else "",
            "until": kit.day(item.get("storedUntil")) if stage == "pickup" else ""}
