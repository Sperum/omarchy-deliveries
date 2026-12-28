"""GLS, by the search on its Czech site, which also knows parcels from abroad.

The history needs the recipient's postcode, so only the current step is shown.
"""
import html
import re

import kit


class Service(kit.Parcels):
    name = "GLS"
    COLORS = ("#ffd100", "#061ab1")
    # Czech numbers have 10 digits from 50, or a zero before them; foreign ones have 11.
    NUMBER = ALONE = r"50\d{8}|\d{11}"
    WRITTEN = r"(?i:match=)(?:50\d{8}|\d{11})"
    PAGE = "https://gls-group.eu/CZ/en/parcel-tracking?match="
    URL = "https://gls-group.eu/app/service/open/rest/CZ/"
    STAGES = {
        "PREADVICE": "registered", "PROCESSING": "registered", "INTRANSIT": "transit", "INWAREHOUSE": "transit",
        "INPICKUP": "transit", "MULTIPACK": "transit", "INDELIVERY": "out", "DELIVEREDPS": "pickup", "DELIVERED": "delivered",
        "NOTPICKEDUP": "returned", "RETURNED": "returned", "NOTDELIVERED": "attention", "CANCELLED": "attention",
        "CANCELED": "attention", "UNAVAILABLE": "attention"}

    @classmethod
    def number(cls, written):
        return re.sub(r"\D", "", written)

    @classmethod
    def look_up(cls, number):
        spoken = "cs" if kit.language() == "cs" else "en"
        answer = kit.request_json(f"{cls.URL}{spoken}/rstt029?match={number}&type=&caller=witt002", cls.HEADERS)
        parcels = kit.dig(answer, "tuStatus")
        found = next((p for p in parcels if kit.dig(p, "tuNo") == number), None) if isinstance(parcels, list) else None
        if not found or not isinstance(found.get("progressBar"), dict):
            raise kit.ServiceError("unexpected tracking answer")
        return found

    @classmethod
    def parse(cls, answer):
        progress = answer["progressBar"]
        stage = "returned" if progress.get("retourFlag") is True else cls.STAGES.get(str(progress.get("statusInfo")), "unknown")
        text = html.unescape(re.sub(r"<[^>]*>", "", str(progress.get("statusText") or "")[:1000]))
        return {"stage": stage, "changed": kit.day(answer.get("date")),
                "note": kit.clean(text) if stage in ("unknown", "attention") else ""}
