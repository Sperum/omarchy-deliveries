"""Food orders from foodora.cz."""
import re
import time
from datetime import datetime, timedelta

import kit


class Service(kit.Orders):
    """foodora.cz. Renewing its session sits behind a robot check, which is the
    user's to answer: when the session ends the widget asks for a sign-in, and
    the kept browser profile usually makes that a single click."""
    name = "Foodora"
    COLORS = ("#ff4f93", "#d70f64")
    DOMAIN, SIGN_IN, COOKIE = "foodora.cz", "https://www.foodora.cz/", "token"
    KEEP_PROFILE = True
    SHORT_SESSION = True       # an hour
    API = "https://cz.fd-api.com/api/v5/tracking/"
    HEADERS = {"Accept": "application/json", "X-FP-API-KEY": "volo", "User-Agent": kit.AGENT}

    @classmethod
    def fetch(cls, path, token):
        data = kit.dig(kit.request_json(cls.API + path, {**cls.HEADERS, "Authorization": "Bearer " + token}), "data")
        if not isinstance(data, dict):
            raise kit.ServiceError("unexpected answer")
        return data

    def get(self, path):
        token = self.secret.get("access")
        if not token or time.time() > (self.secret.get("expires") or 9e15):
            raise kit.AuthError("session ended")
        return self.fetch(path, token)

    @classmethod
    def usable(cls, token):
        """A visitor's token does not open the order list; a customer's does."""
        if time.time() > (kit.jwt_expiry(token) or 9e15):
            return False
        try:
            cls.fetch("active-orders", token)
            return True
        except (kit.AuthError, kit.ServiceError):
            return False

    def connect(self, token):
        self.save({"access": token, "expires": kit.jwt_expiry(token)})

    def poll(self, followed):
        orders = self.get("active-orders").get("active_orders") or []
        if not isinstance(orders, list):
            raise kit.ServiceError("unexpected order list")
        orders = {o["code"]: o for o in orders if isinstance(kit.dig(o, "code"), str)}
        codes = [c for c in dict.fromkeys([*orders, *followed]) if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", c)]
        return [self.parse(c, orders.get(c, {}), self.get("orders/" + c)) for c in codes[:kit.MAX_ORDERS]]

    @staticmethod
    def stage(order, flags, words):
        if flags.get("is_canceled") or flags.get("is_cancelled") or "CANCEL" in words:
            return "cancelled"
        if flags.get("is_delivered") or flags.get("is_completed") or order.get("is_delivered") is True:
            return "delivered"
        if flags.get("is_picked_up") or flags.get("is_picked_up_by_rider"):
            return "delivering"
        for found, stage in (("PICKED", "delivering"), ("ON_THE_WAY", "delivering"), ("ARRIVED", "delivering"),
                             ("DELIVERED", "delivered"), ("PREPARING", "preparing"), ("COOKING", "preparing"),
                             ("ACCEPTED_BY_VENDOR", "preparing"), ("ACCEPTED", "accepted"), ("RECEIVED", "received")):
            if found in words:
                return stage
        return "unknown"

    @staticmethod
    def window(text, confirmed):
        """"12:15 — 12:30", on the day and in the time zone of the confirmed time."""
        times = re.findall(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", text) if isinstance(text, str) else []
        try:
            day = datetime.fromisoformat(confirmed["date_timezone_offset"])
        except (TypeError, KeyError, ValueError):
            return None, None
        if len(times) != 2 or day.tzinfo is None:
            return None, None
        ends = [day.replace(hour=int(h), minute=int(m), second=0, microsecond=0) for h, m in times]
        if ends[1] < ends[0]:      # across midnight
            if day.hour < 12:
                ends[0] -= timedelta(days=1)
            else:
                ends[1] += timedelta(days=1)
        return tuple(int(e.timestamp() * 1000) for e in ends)

    @classmethod
    def parse(cls, code, listed, order):
        flags = order.get("status_flags") if isinstance(order.get("status_flags"), dict) else {}
        status = order.get("current_status") or order.get("status")
        words = " ".join(str(w) for w in (
            [status.get("message"), status.get("internal_status_code")] if isinstance(status, dict) else [status])).upper()
        stage = cls.stage({**order, **listed}, flags, words)

        def number(value):
            try:
                return float(value) if not isinstance(value, bool) and 0 <= float(value) <= 1440 else None
            except (TypeError, ValueError):
                return None

        def place(value):
            try:
                point = [float(value["longitude"]), float(value["latitude"])]
            except (TypeError, KeyError, ValueError):
                return None
            return kit.lon_lat(point) if point != [0, 0] else None    # 0,0 means "no position"

        promised = kit.dig(listed, "delivery", "time") or {}
        span = order.get("delivery_time_range") or promised.get("time_range")
        low, high = number(kit.dig(span, "lower")), number(kit.dig(span, "upper"))
        minutes = next((m for m in (number(order.get("eta")), number(kit.dig(span, "median")), low, high)
                        if m is not None), None)
        now = time.time() * 1000
        at = lambda m: None if m is None else int(now + m * 60000)
        here, home = place(order.get("courier")), place(order.get("delivery_address") or order.get("order_address"))
        products = order.get("order_products")
        low_ms, high_ms = at(low), at(high)
        if high_ms is None:
            low_ms, high_ms = cls.window(kit.dig(span, "range"), order.get("confirmed_delivery_time"))
        moving = stage == "delivering" and here is not None
        messages = kit.dig(listed, "status_messages") or kit.dig(order, "status_messages")
        return {
            "id": code,
            "title": kit.clean(kit.dig(listed, "vendor", "name") or kit.dig(order, "vendor", "name")) or cls.name,
            "stage": stage, "note": kit.clean(kit.dig(messages, "subtitle"), 120),
            "etaMs": at(minutes), "etaMinMs": low_ms, "etaMaxMs": high_ms,
            "distance": kit.metres(here, home) if moving and home else None,
            "route": kit.route_done(place(order.get("vendor")), here, home) if moving else None,
            "courier": (kit.clean(kit.dig(order, "courier", "name"), 40).split() or [""])[0] if moving else "",
            "itemList": (listing := kit.item_list(products, "quantity")),
            "orderNumber": kit.clean(code, 20), "items": sum(i["count"] for i in listing) or (len(products) if isinstance(products, list) else 0),
        }

    def answers(self):
        orders = self.get("active-orders")
        yield "active-orders", orders
        for order in (orders.get("active_orders") or [])[:1]:
            yield "tracking", self.get("orders/" + order["code"])
