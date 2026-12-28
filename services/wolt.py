"""Wolt food orders, through the services behind wolt.com."""
import getpass
import re
import time

import kit


class Service(kit.Orders):
    name = "Wolt"
    COLORS = ("#1fb6f2", "#0079b0")
    DOMAIN, SIGN_IN, COOKIE = "wolt.com", "https://wolt.com/", "__wrtoken"
    AUTH = "https://authentication.wolt.com/v1/wauth2/access_token"
    ORDERS = "https://consumer-api.wolt.com/order-xp/web/v1/pages/orders?limit=5"
    TRACKING = "https://restaurant-api.wolt.com/v2/order_details/purchase_tracking/"
    HEADERS = {"Origin": "https://wolt.com", "Referer": "https://wolt.com/", "Accept": "application/json",
               "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) " + kit.AGENT}
    STAGES = {"received": "received", "acknowledged": "accepted", "production": "preparing",
              "ready": "ready", "picked_up": "delivering", "delivered": "delivered",
              "rejected": "cancelled", "refunded": "cancelled", "cancelled": "cancelled"}

    def refresh(self):
        """Wolt replaces the refresh token on every use, so save it at once."""
        token = self.secret.get("refresh")
        if not token:
            raise kit.AuthError("not connected")
        answer = kit.request_json(self.AUTH, self.HEADERS, {"grant_type": "refresh_token", "refresh_token": token})
        access, renewed = kit.dig(answer, "access_token"), kit.dig(answer, "refresh_token")
        if not (isinstance(access, str) and access and isinstance(renewed, str) and renewed):
            raise kit.ServiceError("unexpected sign-in answer")
        lifetime = answer.get("expires_in")
        lifetime = lifetime if isinstance(lifetime, (int, float)) else 1800
        self.save({"refresh": renewed, "access": access, "expires": time.time() + lifetime})

    def get(self, url):
        if not self.secret.get("access") or time.time() > self.secret.get("expires", 0) - 120:
            self.refresh()
        for attempt in (0, 1):
            try:
                return kit.request_json(url, {**self.HEADERS, "Platform": "Web",
                                          "Authorization": "Bearer " + self.secret["access"]})
            except kit.AuthError:
                if attempt:
                    raise
                self.refresh()

    def poll(self, followed):
        """Orders in progress, plus `followed` ones to learn how they ended."""
        orders = kit.dig(self.get(self.ORDERS), "orders")
        if not isinstance(orders, list):
            raise kit.ServiceError("unexpected order list")
        ids = [kit.dig(o, "purchase_id") for o in orders
               if kit.dig(o, "telemetry", "order_status_type") == "IN_PROGRESS"]
        ids = [i for i in dict.fromkeys(ids + followed)
               if isinstance(i, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", i)]
        return [self.parse(i, self.get(self.TRACKING + i)) for i in ids[:kit.MAX_ORDERS]]

    @classmethod
    def parse(cls, order_id, data):
        order = kit.dig(data, "order_details")
        if isinstance(order, list):
            order = order[0] if order else None
        if not isinstance(order, dict):
            raise kit.ServiceError("unexpected tracking answer")
        drivers = data.get("drivers") or order.get("drivers")
        drivers = [d for d in drivers if isinstance(d, dict)] if isinstance(drivers, list) else []
        courier = next((d for d in drivers if d.get("delivering_your_order")), None)

        stage = cls.STAGES.get(order.get("status"), "unknown")
        if stage == "ready" and courier:
            stage = "delivering"
        distance = route = None
        if stage == "delivering" and courier:
            here, home = kit.lon_lat(courier.get("location")), kit.lon_lat(order.get("delivery_location"))
            distance = kit.metres(here, home) if here and home else None
            route = kit.route_done(kit.lon_lat(order.get("venue_coordinates")), here, home)
        items = order.get("items")
        return {
            "id": order_id,
            "title": kit.clean(order.get("venue_name") or kit.dig(order, "venue", "name")) or cls.name,
            "stage": stage, "note": "",
            "etaMs": kit.epoch_ms(kit.dig(courier, "delivery_eta")) or kit.epoch_ms(order.get("delivery_eta")),
            "etaMinMs": kit.epoch_ms(order.get("delivery_eta_min")),
            "etaMaxMs": kit.epoch_ms(order.get("delivery_eta_max")),
            "distance": distance, "route": route, "courier": "",
            "itemList": (listing := kit.item_list(items, "count")),
            "orderNumber": kit.clean(order.get("order_number"), 20),
            "items": sum(i["count"] for i in listing) or (len(items) if isinstance(items, list) else 0),
        }

    @staticmethod
    def ask():
        print("Connect Wolt\n")
        print("  1. Open a private browser window and sign in at https://wolt.com")
        print("  2. Press F12, then Application > Cookies > https://wolt.com")
        print("  3. Copy the value of the cookie named __wrtoken")
        print("  4. Close the private window without signing out\n")
        print("The value gives access to your Wolt account: paste it only here.")
        print("It is kept in your keyring and is not shown as you paste.\n")
        token = kit.session_value(getpass.getpass("__wrtoken: "))
        if not token:
            raise kit.ServiceError("nothing pasted")
        return token

    def connect(self, token):
        self.secret = {"refresh": token}
        self.refresh()

    def answers(self):
        orders = self.get(self.ORDERS)
        yield "orders", orders
        for order in (kit.dig(orders, "orders") or [])[:1]:
            yield "tracking", self.get(self.TRACKING + order["purchase_id"])
