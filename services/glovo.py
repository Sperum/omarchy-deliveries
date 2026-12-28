"""Glovo food orders, through the services behind glovoapp.com.

What the answers mean was learnt from Glovo Tracker (Carloj005) and ha-glovo
(ClusterM). Not yet tried with a real order by this plugin's author.
"""
import re
import time

import kit


class Service(kit.Orders):
    name = "Glovo"
    COLORS = ("#ffc244", "#00856f")
    DOMAIN, SIGN_IN, COOKIE = "glovoapp.com", "https://glovoapp.com/", "glovo_auth_info"
    # The cookie says that someone signed in, but lasts 20 minutes; this lasts.
    STORAGE = ("https://glovoapp.com/robots.txt", "glovo_refresh_token")
    API = "https://api.glovoapp.com"
    HEADERS = {"Accept": "application/json", "User-Agent": kit.AGENT}

    def refresh(self):
        """Glovo replaces the refresh token on every use, so save it at once."""
        token = self.secret.get("refresh")
        if not token:
            raise kit.AuthError("not connected")
        answer = kit.request_json(self.API + "/oauth/refresh", self.HEADERS, body={"refreshToken": token})
        access, renewed = kit.dig(answer, "accessToken"), kit.dig(answer, "refreshToken")
        if not (isinstance(access, str) and access and isinstance(renewed, str) and renewed):
            raise kit.ServiceError("unexpected sign-in answer")
        self.save({"refresh": renewed, "access": access, "expires": kit.jwt_expiry(access) or time.time() + 600})

    def get(self, path):
        if not self.secret.get("access") or time.time() > self.secret.get("expires", 0) - 60:
            self.refresh()
        for attempt in (0, 1):
            try:
                return kit.request_json(self.API + path, {**self.HEADERS, "Authorization": self.secret["access"]})
            except kit.AuthError:
                if attempt:
                    raise
                self.refresh()

    def connect(self, token):
        self.secret = {"refresh": token}
        self.refresh()

    def tracking(self, order):
        return self.get(f"/v1/customer/orders/{order}/tracking/summary?origin=ORDER_TRACKING&initial=true")

    def poll(self, followed):
        rows = kit.dig(self.get("/v3/customer/orders-list?offset=0&limit=5"), "rows")
        if not isinstance(rows, list):
            raise kit.ServiceError("unexpected order list")
        rows = {str(kit.dig(r, "data", "orderId")): r["data"] for r in rows
                if re.fullmatch(r"\d{1,20}", str(kit.dig(r, "data", "orderId")))}
        active = [i for i, row in rows.items() if row.get("layoutType") == "ACTIVE_ORDER"]
        followed = [i for i in followed if re.fullmatch(r"\d{1,20}", i)]
        found = []
        for i in list(dict.fromkeys(active + followed))[:kit.MAX_ORDERS]:
            try:
                found.append(self.parse(i, self.tracking(i), rows.get(i), self.details(i)))
            except kit.NotFound:
                pass
        if not found and rows:      # an order for later is not listed as active
            newest, row = next(iter(rows.items()))
            try:
                answer = self.tracking(newest)
            except kit.ServiceError:
                return found
            if kit.dig(answer, "step") == "SCHEDULED":
                found.append(self.parse(newest, answer, row, self.details(newest)))
        return found

    def details(self, order):
        """Names and items: nice to have, so no reason to fail."""
        try:
            answer = self.get("/v3/customer/orders/" + order)
        except kit.ServiceError:
            return {}
        return answer if isinstance(answer, dict) else {}

    @staticmethod
    def stage(step, store, couriers):
        if step in ("DELIVERED", "CANCELED", "CANCELLED", "SCHEDULED"):
            return {"DELIVERED": "delivered", "SCHEDULED": "received"}.get(step, "cancelled")
        if step != "IN_PROGRESS":
            return "unknown"
        if "ON_THE_WAY" in couriers or "ARRIVING" in couriers:
            return "delivering"
        return "ready" if store == "READY" else "preparing" if store == "PREPARING" or couriers else "accepted"

    @classmethod
    def parse(cls, order, answer, row, details):
        data = kit.dig(answer, "data") or {}
        event = kit.dig(data, "event", "data") or {}
        # One order can be split between couriers: "ARRIVING,ON_THE_WAY".
        couriers = [c.strip() for c in str(event.get("courierStatus") or "").split(",") if c.strip()]
        stage = cls.stage(kit.dig(answer, "step"), event.get("partnerStatus"), couriers)

        now = time.time()
        text = kit.dig(data, "eta", "text")
        window, eta = kit.clock_window(text, now) or (None, None), None
        if window[0]:
            eta = sum(window) // 2
        elif re.fullmatch(r"\d{1,3}", str(event.get("estimatedTimeOfArrival"))):
            eta = int((now + int(event["estimatedTimeOfArrival"]) * 60) * 1000)
        elif stage == "received":
            window = kit.epoch_ms(details.get("scheduledTime")), kit.epoch_ms(details.get("scheduledTimeEnd"))
            eta = window[0]

        markers = data.get("markers")
        markers = [(m.get("type"), kit.lon_lat([m.get("longitude"), m.get("latitude")]))
                   for m in (markers if isinstance(markers, list) else []) if isinstance(m, dict)]
        spots = lambda kind: [spot for found, spot in markers if found == kind and spot]
        home, store = (spots("DROP_OFF") or [None])[0], (spots("PICK_UP") or [None])[0]
        near = min(spots("COURIER"), key=lambda s: kit.metres(s, home), default=None) if home else None
        moving = stage == "delivering" and near is not None
        listing = kit.item_list(details.get("products"), "quantity")
        return {
            "id": order, "title": kit.clean(details.get("storeName") or kit.dig(row, "content", "title")) or cls.name,
            "stage": stage, "etaMs": eta, "etaMinMs": window[0], "etaMaxMs": window[1],
            "distance": kit.metres(near, home) if moving else None,
            "route": kit.route_done(store, near, home) if moving else None,
            "courier": (kit.clean(kit.dig(details, "courier", "name"), 40).split() or [""])[0] if moving else "",
            "itemList": listing, "items": sum(i["count"] for i in listing),
            "orderNumber": kit.clean(details.get("code"), 20)}

    def answers(self):
        orders = self.get("/v3/customer/orders-list?offset=0&limit=5")
        yield "orders-list", orders
        for row in (kit.dig(orders, "rows") or [])[:1]:
            yield "tracking", self.tracking(int(kit.dig(row, "data", "orderId")))
            yield "details", self.get(f"/v3/customer/orders/{int(kit.dig(row, 'data', 'orderId'))}")
