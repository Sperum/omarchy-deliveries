"""AliExpress, Temu and the like, by Cainiao, which brings their parcels from
China. The codes' meaning was learnt from ha-parcel-integrations."""
import kit


class Service(kit.Parcels):
    name = "AliExpress (Cainiao)"
    COLORS = ("#ff5c5c", "#d3031c")
    # LP00000000000000, or a postal number other than a Czech one.
    NUMBER = r"LP\d{10,18}|[A-Z]{2}\d{9}(?!CZ)[A-Z]{2}"
    PAGE = "https://global.cainiao.com/detail.htm?mailNoList="
    URL = "https://global.cainiao.com/global/detail.json?lang=en-US&mailNos="
    STAGES = {
        **dict.fromkeys(("GWMS_ACCEPT", "GWMS_PACKAGE", "PRE_READY_TO_SHIP", "CONSIGN"), "registered"),
        **dict.fromkeys(("GSTA_INFORM_BUYER", "GTMS_WAIT_SELF_PICK", "GTMS_STA_SIGNED"), "pickup"),
        "GTMS_DO_DEPART": "out", "GTMS_SIGNED": "delivered"}
    ON_THE_WAY = ("GWMS_", "CW_", "PU_", "SC_", "CC_", "LH_", "TD_", "GTMS_", "LAST_MILE_", "COMMON_")

    @classmethod
    def look_up(cls, number):
        answer = kit.request_json(cls.URL + number, cls.HEADERS)
        parcels = kit.dig(answer, "module")
        found = next((p for p in parcels if kit.dig(p, "mailNo") == number), None) if isinstance(parcels, list) else None
        if not found or not isinstance(found.get("detailList"), list):
            raise kit.ServiceError("unexpected tracking answer")
        if not found["detailList"]:
            raise kit.NotFound("unknown parcel")
        return found

    @classmethod
    def stage(cls, code):
        code = str(code)
        if code.endswith(("FAILURE", "EXCEPTION")):
            return "attention"
        return cls.STAGES.get(code) or ("transit" if code.startswith(cls.ON_THE_WAY) else None)

    @classmethod
    def parse(cls, answer):
        events = sorted((e for e in answer["detailList"] if isinstance(e, dict) and kit.epoch_ms(e.get("time"))),
                        key=lambda e: kit.epoch_ms(e["time"]))
        stage = next(filter(None, (cls.stage(e.get("actionCode")) for e in reversed(events))), "unknown")
        history = [{"date": kit.local_day(e["time"]), "text": kit.clean(e.get("standerdDesc") or e.get("desc"), 160), "place": ""}
                   for e in events]
        return {"stage": stage, "changed": history[-1]["date"] if history else "",
                "note": history[-1]["text"][:80] if history and stage in ("unknown", "attention") else "",
                "history": [h for h in history if h["text"]][-12:],
                "expected": {"date": kit.local_day(kit.dig(answer, "globalEtaInfo", "deliveryMaxTime"))}}
