"""One by Allegro in Czechia: formerly WE|DO, In Time and Uloženka."""
import kit


class Service(kit.Parcels):
    name = "One by Allegro"
    COLORS = ("#ff7a33", "#d14a00")
    NUMBER = r"\d(?:[A-Z]{2}|\d[A-Z])\d{8}"      # 1AM00000000, 46P00000000
    PAGE = "https://onedelivery.cz/sledovani-zasilky?numer="
    URL = "https://edge.onedelivery.cz/one/tracking?packageNo="
    # The answer has no codes, only sentences: the first match below decides.
    WORDS = (
        ("not been delivered", "attention"), ("back to the sender", "returned"), ("returned to the sender", "returned"),
        ("expired", "attention"), ("pick-up point is not available", "attention"), ("pick-up", "pickup"),
        ("been delivered", "delivered"), ("released for delivery", "out"), ("prepared by the sender", "registered"),
        *((words, "attention") for words in ("lost", "refused", "unable", "failed", "notice", "no parcel", "no space")),
        *((words, "transit") for words in ("accepted at", "dispatched", "picked up", "transferred", "redirected", "delay")))

    @classmethod
    def look_up(cls, number):
        answer = kit.request_json(cls.URL + number, {**cls.HEADERS, "Accept": "application/vnd.allegro.internal.v1+json",
                                                     "Accept-Language": "en-US"})
        scans = kit.dig(answer, "status")
        if not isinstance(scans, list):
            raise kit.ServiceError("unexpected tracking answer")
        if not scans:
            raise kit.NotFound("unknown parcel")
        return answer

    @classmethod
    def stage(cls, sentence):
        return next((stage for words, stage in cls.WORDS if words in sentence.lower()), None)

    @classmethod
    def parse(cls, answer):
        scans = [(kit.epoch_ms(s.get("eventTimestamp")), kit.clean(s.get("description"), 160)) for s in answer["status"] if isinstance(s, dict)]
        scans = sorted(s for s in scans if s[0] and s[1])
        stage = next(filter(None, (cls.stage(text) for _, text in reversed(scans))), "unknown")
        return {"stage": stage, "changed": kit.local_day(scans[-1][0]) if scans else "",
                "note": scans[-1][1][:80] if scans and stage in ("unknown", "attention") else "",
                "history": [{"date": kit.local_day(at), "text": text, "place": ""} for at, text in scans][-12:]}
