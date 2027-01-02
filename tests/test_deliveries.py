"""Run with: python3 tests/test_deliveries.py (no network, no keyring)."""
import importlib.machinery, importlib.util, os, sys, tempfile, unittest
from unittest import mock

sys.dont_write_bytecode = True
TMP = tempfile.mkdtemp()
os.environ.update(XDG_STATE_HOME=TMP, XDG_RUNTIME_DIR=TMP)
PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "deliveries")
loader = importlib.machinery.SourceFileLoader("deliveries", PATH)
d = importlib.util.module_from_spec(importlib.util.spec_from_loader("deliveries", loader))
loader.exec_module(d)


def payload(status="ready", location=(14.4378, 50.0755), mine=True, **extra):
    return {"order_details": {"status": status, "venue_name": "Bistro", "delivery_eta": {"$date": 1798480000000},
                              "delivery_location": {"coordinates": {"coordinates": [14.4400, 50.0800]}},
                              "items": [1, 2], "order_number": "42", **extra},
            "drivers": [{"delivering_your_order": mine, "location": list(location)}]}


class Parsing(unittest.TestCase):
    def test_courier(self):
        item = d.SERVICES["wolt"].parse("a", payload())
        self.assertEqual((item["stage"], item["items"], item["etaMs"]), ("delivering", 2, 1798480000000))
        self.assertTrue(450 < item["distance"] < 600)

    def test_courier_on_another_order(self):
        item = d.SERVICES["wolt"].parse("a", payload(mine=False))
        self.assertEqual((item["stage"], item["distance"]), ("ready", None))

    def test_list_and_iso(self):
        item = d.SERVICES["wolt"].parse("a", {"order_details": [{"status": "picked_up", "venue": {"name": "X"},
                                                     "delivery_eta": "2026-12-28T20:15:00Z"}]})
        self.assertEqual((item["title"], item["stage"]), ("X", "delivering"))
        self.assertIsNotNone(item["etaMs"])

    def test_hostile_values(self):
        item = d.SERVICES["wolt"].parse("a", payload(status="new", venue_name='<img src="https://example.invalid/t">\n' + "x" * 500,
                                         delivery_eta={"$date": "nope"}, delivery_location=[1, "2"]))
        self.assertNotRegex(item["title"], r"[<>\n]")
        self.assertLessEqual(len(item["title"]), 80)
        self.assertEqual((item["stage"], item["etaMs"]), ("unknown", None))
        with self.assertRaises(d.kit.ServiceError):
            d.SERVICES["wolt"].parse("a", {"order_details": None})


class Polling(unittest.TestCase):
    def setUp(self):
        if os.path.exists(d.kit.CACHE):
            os.unlink(d.kit.CACHE)
        d.set_connected("wolt", True)
        self.clock = 1798470000.0

    def step(self, *items, error=None):
        self.clock += 60
        with mock.patch.object(d.time, "time", lambda: self.clock), \
             mock.patch.object(d.kit, "load_secret", lambda s: {}), \
             mock.patch.object(d.SERVICES["wolt"], "poll", side_effect=error, return_value=list(items)) as call:
            result = d.poll()
        self.followed = call.call_args.args[0] if call.called else None
        return result, [e["type"] for e in result["events"]]

    def test_life_of_an_order(self):
        parse = d.SERVICES["wolt"].parse
        self.assertEqual(self.step()[0]["pollSeconds"], d.kit.IDLE_POLL)
        self.assertEqual(self.step(parse("a", payload("production", mine=False)))[1], [])
        result, events = self.step(parse("a", payload()))
        self.assertEqual((result["pollSeconds"], events), (d.kit.COURIER_POLL, ["delivering"]))
        near = parse("a", payload(location=(14.4400, 50.0790)))
        self.assertEqual(self.step(near)[1], ["close"])
        self.assertEqual(self.step(near)[1], [])
        self.assertEqual(self.step(parse("a", payload("delivered")))[1], ["delivered"])
        self.assertEqual(len(self.step()[0]["deliveries"]), 1)
        self.assertEqual(self.followed, [])
        self.clock += d.kit.DELIVERED_SECONDS
        self.assertEqual(self.step()[0]["deliveries"], [])

    def test_failure_keeps_last_known(self):
        self.step(d.SERVICES["wolt"].parse("a", payload()))
        result, _ = self.step(error=d.kit.ServiceError("HTTP 500"))
        self.assertEqual((len(result["deliveries"]), result["status"]), (1, {"wolt": "error"}))
        self.assertEqual(self.step(error=d.kit.AuthError("x"))[0]["status"], {"wolt": "signin"})
        self.assertEqual(self.step()[0]["status"], {"wolt": "signin"})
        self.assertIsNone(self.followed)            # not asked again until a new sign-in
        d.set_connected("wolt", True)
        self.assertEqual(self.step()[0]["status"], {"wolt": "ok"})

    def test_order_leaves_after_its_session_ended(self):
        self.step(d.SERVICES["wolt"].parse("a", payload()))
        self.assertEqual(len(self.step(error=d.kit.AuthError("x"))[0]["deliveries"]), 1)
        self.assertEqual(len(self.step()[0]["deliveries"]), 1)
        self.clock += d.kit.LOST_SECONDS
        result, events = self.step()
        self.assertEqual((result["deliveries"], result["status"], events), ([], {"wolt": "signin"}, []))

    def test_second_monitor_uses_cache_without_events(self):
        self.step(d.SERVICES["wolt"].parse("a", payload("production", mine=False)))
        self.step(d.SERVICES["wolt"].parse("a", payload()))
        with mock.patch.object(d.time, "time", lambda: self.clock + 1), \
             mock.patch.object(d.SERVICES["wolt"], "poll", side_effect=AssertionError):
            result = d.poll()
        self.assertEqual((len(result["deliveries"]), result["events"]), (1, []))


class Tokens(unittest.TestCase):
    def test_rotated_token_is_saved(self):
        with mock.patch.object(d.kit, "load_secret", lambda s: {"refresh": "old"}), \
             mock.patch.object(d.kit, "save_secret") as save, \
             mock.patch.object(d.kit, "request_json", side_effect=[
                 {"access_token": "A", "refresh_token": "new", "expires_in": 1800}, {"orders": []}]):
            self.assertEqual(d.SERVICES["wolt"]().poll([]), [])
        self.assertEqual(save.call_args.args[1]["refresh"], "new")


class FoodoraParsing(unittest.TestCase):
    LISTED = {"code": "a1-b2", "vendor": {"name": "Pho"}, "status_messages": {"subtitle": "Soon <b>there</b>"}}

    def parse(self, **order):
        return d.SERVICES["foodora"].parse("a1-b2", self.LISTED, order)

    def test_on_the_way(self):
        item = self.parse(status_flags={"is_active": True, "is_picked_up": True}, eta=16,
                          delivery_time_range={"lower": "10", "upper": 20},
                          courier={"latitude": "50.0755", "longitude": 14.4378},
                          delivery_address={"latitude": 50.08, "longitude": 14.44})
        self.assertEqual((item["title"], item["stage"]), ("Pho", "delivering"))
        self.assertAlmostEqual(item["etaMs"] / 1000, d.time.time() + 960, delta=5)
        self.assertLess(item["etaMinMs"], item["etaMaxMs"])
        self.assertTrue(450 < item["distance"] < 600)
        self.assertNotRegex(item["note"], "[<>]")

    def test_stages(self):
        for message, stage in (("RESTAURANTS_OTP_OD_PROGRESS_PREPARING", "preparing"),
                               ("shop.order.status.message_order_accepted_by_vendor", "preparing"),
                               ("X_ON_THE_WAY", "delivering"), ("X_DELIVERED", "delivered"), ("huh", "unknown")):
            self.assertEqual(self.parse(current_status={"message": message})["stage"], stage)
        self.assertEqual(self.parse(status_flags={"is_canceled": True})["stage"], "cancelled")

    def test_card_details(self):
        listed = {**self.LISTED, "delivery": {"time": {"time_range": {"range": "23:50 — 00:05", "lower": ""}}}}
        item = d.SERVICES["foodora"].parse("a1-b2", listed, {
            "status_flags": {"is_picked_up": True}, "vendor": {"latitude": 50.0, "longitude": 14.0},
            "courier": {"name": "Jan <b>Novak</b>", "latitude": 50.0, "longitude": 14.01},
            "delivery_address": {"latitude": 50.0, "longitude": 14.04},
            "confirmed_delivery_time": {"date_timezone_offset": "2026-12-28T23:58:00+01:00"},
            "order_products": [{"name": "Pho <i>", "quantity": 2}, {"name": "Tea", "quantity": "x"}, 7, {"quantity": 1}]})
        self.assertEqual(item["etaMaxMs"] - item["etaMinMs"], 15 * 60000)
        self.assertAlmostEqual(item["route"], 0.25, places=2)
        self.assertEqual(item["courier"], "Jan")
        self.assertEqual([i["count"] for i in item["itemList"]], [2, 1])
        self.assertNotRegex(str(item["itemList"]), "[<>]")

    def test_courier_unnamed_until_moving(self):
        item = self.parse(courier={"name": "Jan", "latitude": 0, "longitude": 0})
        self.assertEqual((item["courier"], item["route"]), ("", None))

    def test_missing_and_odd_values(self):
        item = self.parse(eta="soon", courier={"latitude": 0, "longitude": 0}, status_flags="x", delivery_time_range=3)
        self.assertEqual((item["stage"], item["etaMs"], item["distance"]), ("unknown", None, None))

    def test_ended_session_stays_offline(self):
        with mock.patch.object(d.kit, "load_secret", lambda s: {"access": "t", "expires": 1}), \
             mock.patch.object(d.kit, "request_json", side_effect=AssertionError), self.assertRaises(d.kit.AuthError):
            d.SERVICES["foodora"]().poll([])


class GlovoParsing(unittest.TestCase):
    NOW = 1798470000.0

    def parse(self, step="IN_PROGRESS", details=None, eta=None, markers=(), **event):
        answer = {"step": step, "data": {"eta": eta, "markers": list(markers), "event": {"data": event}}}
        with mock.patch.object(d.time, "time", lambda: self.NOW):
            return d.SERVICES["glovo"].parse("7", answer, {"content": {"title": "Taco <b>bar"}}, details or {})

    def test_stages(self):
        for step, store, courier, stage in (
                ("IN_PROGRESS", None, None, "accepted"), ("IN_PROGRESS", "PREPARING", None, "preparing"),
                ("IN_PROGRESS", "READY", "WAITING", "ready"), ("IN_PROGRESS", "READY", "ARRIVING,ON_THE_WAY", "delivering"),
                ("DELIVERED", "READY", "ARRIVING", "delivered"), ("CANCELED", None, None, "cancelled"), (None, 3, [], "unknown")):
            self.assertEqual(self.parse(step, partnerStatus=store, courierStatus=courier)["stage"], stage)

    def test_on_the_way(self):
        spots = [{"type": kind, "latitude": 50.0, "longitude": lon}
                 for kind, lon in (("PICK_UP", 14.0), ("COURIER", 14.01), ("DROP_OFF", 14.04), ("COURIER", 14.001))]
        item = self.parse(courierStatus="ON_THE_WAY", estimatedTimeOfArrival="16", eta={"text": "16 minutes left"}, markers=spots,
                          details={"storeName": "Taco", "code": "AB1", "courier": {"name": "Ana Lopez"},
                                   "products": [{"name": "Taco", "quantity": 2}]})
        self.assertEqual((item["title"], item["courier"], item["items"], item["orderNumber"]), ("Taco", "Ana", 2, "AB1"))
        self.assertEqual((item["etaMs"], item["etaMinMs"]), (int((self.NOW + 960) * 1000), None))
        self.assertAlmostEqual(item["route"], 0.25, places=2)      # the nearest of the two couriers

    def test_window_and_odd_values(self):
        start = d.time.strftime("%H:%M", d.time.localtime(self.NOW + 1200))
        end = d.time.strftime("%H:%M", d.time.localtime(self.NOW + 2400))
        item = self.parse(partnerStatus="PREPARING", eta={"text": f"{start} - {end}"})
        self.assertEqual(item["etaMaxMs"] - item["etaMinMs"], 1200000)
        self.assertNotRegex(item["title"], "[<>]")
        item = self.parse(eta="soon", markers=[7, {"type": "COURIER", "latitude": "x"}], estimatedTimeOfArrival=[],
                          details={"products": 3, "courier": "x"})
        self.assertEqual((item["etaMs"], item["distance"], item["items"]), (None, None, 0))

    def test_poll_renews_and_saves_the_session(self):
        rows = {"rows": [{"data": {"orderId": 7, "layoutType": "ACTIVE_ORDER"}}, {"data": {"orderId": "../me"}}, 4]}
        answers = [{"accessToken": "A", "refreshToken": "new"}, rows, {"step": "DELIVERED"}, d.kit.ServiceError("HTTP 500")]
        with mock.patch.object(d.kit, "load_secret", lambda s: {"refresh": "old"}), \
             mock.patch.object(d.kit, "save_secret") as save, mock.patch.object(d.kit, "request_json", side_effect=answers) as call:
            found = d.SERVICES["glovo"]().poll([])
        self.assertEqual((save.call_args.args[0], save.call_args.args[1]["refresh"]), ("glovo", "new"))
        self.assertEqual([(i["id"], i["stage"]) for i in found], [("7", "delivered")])
        self.assertTrue(all(c.args[0].startswith("https://api.glovoapp.com/") for c in call.call_args_list))


class Services(unittest.TestCase):
    """What every file in services/ must offer, and what a bad one must not break."""

    def test_every_service_is_complete(self):
        import glob
        files = {os.path.basename(p)[:-3] for p in glob.glob(os.path.join(Files.ROOT, "services", "*.py"))}
        self.assertEqual(set(d.SERVICES), files)
        self.assertEqual(set(d.ORDERS) ^ set(d.PARCELS), files)
        for name, service in d.SERVICES.items():
            with self.subTest(name):
                self.assertTrue(all(d.re.fullmatch("#[0-9a-f]{6}", c) for c in service.COLORS))
                needs = ("DOMAIN", "SIGN_IN", "COOKIE", "poll", "connect") if name in d.ORDERS else ("NUMBER", "PAGE", "look_up", "parse")
                self.assertEqual([n for n in needs if not hasattr(service, n)], [])

    def test_a_faulty_file_is_left_out(self):
        folder = tempfile.mkdtemp(dir=TMP)
        good = "import kit\nclass Service(kit.Parcels):\n    name = 'Good'\n    COLORS = ('#ffffff', '#000000')\n"
        for name, text in (("good", good), ("syntax", "def"), ("plain", "class Service: pass"), ("empty", ""),
                           ("colourless", "import kit\nclass Service(kit.Orders):\n    name = 'x'\n")):
            with open(os.path.join(folder, name + ".py"), "w") as file:
                file.write(text)
        with mock.patch.object(sys, "stderr"):
            self.assertEqual(list(d.load_services(folder)), ["good"])

    def test_a_crash_in_one_service_stays_there(self):
        for name in ("wolt", "foodora"):
            d.set_connected(name, True)
        with mock.patch.object(d.kit, "load_secret", lambda s: {}), \
             mock.patch.object(d.SERVICES["wolt"], "poll", side_effect=KeyError("x")), \
             mock.patch.object(d.SERVICES["foodora"], "poll", return_value=[{"id": "1", "stage": "ready"}]):
            result = d.poll()
        self.assertEqual((result["status"]["wolt"], result["status"]["foodora"]), ("error", "ok"))
        self.assertEqual([i["serviceName"] for i in result["deliveries"]], ["Foodora"])
        for name in ("wolt", "foodora"):
            d.set_connected(name, False)

    def test_carriers_sharing_a_number(self):
        def carrier(name, answer):
            return type(name, (d.kit.Parcels,), {"ID": name, "name": name, "COLORS": ("", ""), "NUMBER": r"\d{12}", "PAGE": "",
                                                 "look_up": mock.Mock(side_effect=answer), "parse": lambda _answer: {}})
        first, down, second = carrier("a", d.kit.NotFound("x")), carrier("b", d.kit.ServiceError("x")), carrier("c", None)
        with mock.patch.dict(d.PARCELS, {"a": first, "b": down, "c": second}, clear=True):
            self.assertEqual(d.track(d.numbers_in("no 123456789012")), 0)
            self.assertEqual([len(s().parcels) for s in (first, down, second)], [0, 0, 1])
            d.untrack(d.numbers_in("123456789012")[0][1])
            self.assertEqual(second().parcels, [])


class Events(unittest.TestCase):
    def between(self, before, **now):
        return d.events_between(before, {"stage": "preparing", "distance": None, "etaMs": 10_000_000, **now})

    def test_stages_forward_only(self):
        self.assertEqual(self.between(None), [])
        self.assertEqual(self.between({"stage": "accepted"}), ["preparing"])
        self.assertEqual(self.between({"stage": "delivering"}), [])
        self.assertEqual(self.between({"stage": "preparing"}, stage="unknown"), [])

    def test_arrival_time(self):
        self.assertEqual(self.between({"stage": "preparing", "told": 10_000_000 - 299_000}), [])
        self.assertEqual(self.between({"stage": "preparing", "told": 10_000_000 - 300_000}), ["later"])
        self.assertEqual(self.between({"stage": "preparing", "told": 10_000_000 + 400_000}), ["sooner"])
        self.assertEqual(self.between({"stage": "delivered", "told": 1}, stage="delivered"), [])


def parcel(*codes, **attributes):
    return [{"id": "DR1234567890E", "attributes": {"weight": 0.07, **attributes}, "states": {"state": [
        {"id": c, "date": f"2026-12-{10 + i}", "text": f"step <{c}>", "postoffice": "Depo"} for i, c in enumerate(codes)]}}]


class Parcels(unittest.TestCase):
    def setUp(self):
        for path in (d.kit.CACHE, d.kit.PARCELS, d.kit.CONNECTED):
            if os.path.exists(path):
                os.unlink(path)

    def poll(self, answer, at, asked=False):
        with mock.patch.object(d.kit, "request_json", return_value=answer) as call, mock.patch.object(d.time, "time", lambda: at):
            result = d.poll(asked)
        return result, [e["type"] for e in result["events"]], call.call_count

    def test_life_of_a_parcel(self):
        with mock.patch.object(d.kit, "request_json", return_value=parcel("-M")):
            self.assertEqual(d.track(d.numbers_in("Shop\tDR1234567890E")), 0)
        now = 1798470000.0      # 2026-12-28
        result, events, _ = self.poll(parcel("-M"), now)
        self.assertEqual((result["deliveries"][0]["stage"], events, result["pollSeconds"]), ("registered", [], 1800))
        self.assertEqual(self.poll(parcel("-M", "21"), now + 100)[2], 0)              # not asked again yet
        self.assertEqual(self.poll(parcel("-M", "21", "43"), now + 200, True)[1], ["parcel.transit"])
        os.unlink(d.kit.CACHE)                                                             # a restart loses the cache
        result, events, _ = self.poll(parcel("-M", "21", "82", ulozeniDo="2027-01-04"), now + 300)
        self.assertEqual(events, ["parcel.pickup"])
        self.assertEqual((result["deliveries"][0]["until"], result["deliveries"][0]["place"]), ("2027-01-04", "Depo"))
        result, events, _ = self.poll(parcel("-M", "21", "82", "91", "BG1"), now + 9000)
        self.assertEqual((events, len(result["deliveries"])), (["parcel.delivered"], 1))
        self.poll(parcel("-M", "21", "82", "91", "BG1"), now + 99000)
        self.assertEqual(d.SERVICES["balikovna"]().parcels, [])

    def test_unknown_number_and_odd_answers(self):
        for number, answer in (("DR1234567890E", parcel("-3")), ("Z1234567890", {"error": "notFound"})):
            with mock.patch.object(d.kit, "request_json", return_value=answer):
                self.assertEqual(d.track(d.numbers_in(number)), 1)
        self.assertEqual(d.SERVICES["balikovna"]().parcels + d.SERVICES["zasilkovna"]().parcels, [])
        item = d.SERVICES["balikovna"].parse({"attributes": None, "states": {"state": [{"id": 7, "date": 3, "text": None}, 5]}})
        self.assertEqual((item["stage"], item["history"]), ("unknown", []))
        self.assertNotRegex(str(d.SERVICES["balikovna"].parse(parcel("21")[0])), "[<>]")
        for answer in ({}, [], [{"id": "other"}], None, {"item": {"barcode": "9999999999"}}):
            for tracker, number in ((d.SERVICES["balikovna"], "DR1234567890E"), (d.SERVICES["zasilkovna"], "Z1234567890")):
                with mock.patch.object(d.kit, "request_json", return_value=answer), self.assertRaises(d.kit.ServiceError):
                    tracker.look_up(number)

    def test_zasilkovna(self):
        def packet(status, *texts):
            return {"item": {"barcode": "1234567890", "packetStatusId": status, "packetStatus": "Odd <b>one", "sender": "Shop s.r.o.",
                             "branchAddress": "Z-BOX 5", "storedUntil": "2027-01-04 23:59:59", "recipientName": "Nobody Else",
                             "trackingDetails": [{"text": t, "time": f"2026-12-{20 + i} 08:00:00"} for i, t in enumerate(texts)]}}
        with mock.patch.object(d.kit, "request_json", return_value=packet("1", "a")):
            self.assertEqual(d.track(d.numbers_in("Z1234567890")), 0)
        now = 1798470000.0
        self.poll(packet("31", "a"), now)
        result, events, _ = self.poll(packet("2", "a", 'to <a href="https://example.invalid">123</a> &amp; on'), now + 9000)
        item = result["deliveries"][0]
        self.assertEqual((events, item["title"], item["until"], item["place"]), (["parcel.pickup"], "Shop s.r.o.", "2027-01-04", "Z-BOX 5"))
        self.assertEqual(item["history"][-1], {"date": "2026-12-21", "text": "to 123 & on", "place": ""})
        self.assertNotIn("Nobody", open(d.kit.CACHE).read() + open(d.kit.PARCELS).read())
        self.assertEqual(d.SERVICES["zasilkovna"].parse(packet("77")["item"])["note"], "Odd ‹b›one")
        self.assertEqual(self.poll(packet("3", "a", "b"), now + 18000)[1], ["parcel.delivered"])
        with mock.patch.object(d.kit, "request_json", side_effect=d.kit.NotFound("HTTP 404")), mock.patch.object(d.time, "time", lambda: now + 27000):
            d.poll()
        self.assertEqual(d.SERVICES["zasilkovna"]().parcels, [])

    def test_gls(self):
        gls = d.SERVICES["gls"]
        def answer(status, **more):
            return {"tuStatus": [{"tuNo": "5012345678", "date": "2026-12-28", "progressBar": {"statusInfo": status, "statusText": "Odd <b>one</b> &amp; on", **more}}]}
        for status, stage in (("PREADVICE", "registered"), ("INWAREHOUSE", "transit"), ("INDELIVERY", "out"), ("DELIVEREDPS", "pickup"),
                              ("DELIVERED", "delivered"), ("NOTDELIVERED", "attention"), ("NEW", "unknown")):
            with mock.patch.object(d.kit, "request_json", return_value=answer(status)):
                item = gls.parse(gls.look_up("5012345678"))
            self.assertEqual((item["stage"], item["changed"]), (stage, "2026-12-28"))
            self.assertEqual(item["note"], "Odd one & on" if stage in ("attention", "unknown") else "")
        self.assertEqual(gls.parse(answer("INTRANSIT", retourFlag=True)["tuStatus"][0])["stage"], "returned")

    def test_one_by_allegro(self):
        one = d.SERVICES["onebyallegro"]
        for sentence, stage in (("Parcel has been prepared by the sender", "registered"), ("Parcel has been picked up by the courier", "transit"),
                                ("Parcel has been accepted at the branch", "transit"), ("Parcel has been released for delivery", "out"),
                                ("Parcel is awaiting pick-up", "pickup"), ("Parcel has been delivered", "delivered"),
                                ("Time for parcel pick-up has expired", "attention"), ("Destination pick-up point is not available", "attention"),
                                ("Parcel has not been delivered and has returned to the delivery center", "attention"),
                                ("Uncollected parcel returned back to the sender", "returned"), ("Something new", None)):
            self.assertEqual(one.stage(sentence), stage, sentence)
        scans = [{"eventTimestamp": "2026-12-28T12:00:00Z", "description": "Something <i>new"},
                 {"eventTimestamp": "2026-12-27T12:00:00.005Z", "description": "Parcel has been released for delivery"}, 5, {"description": 3}]
        item = one.parse({"status": scans})
        self.assertEqual((item["stage"], item["changed"], [h["text"] for h in item["history"]]),
                         ("out", "2026-12-28", ["Parcel has been released for delivery", "Something ‹i›new"]))
        with mock.patch.object(d.kit, "request_json", return_value={"status": []}), self.assertRaises(d.kit.NotFound):
            one.look_up("1AM00000000")

    def test_aliexpress(self):
        ali = d.SERVICES["aliexpress"]
        for code, stage in (("GWMS_ACCEPT", "registered"), ("LH_DEPART", "transit"), ("CC_IM_FAILURE", "attention"), ("GTMS_DO_DEPART", "out"),
                            ("GTMS_STA_SIGNED", "pickup"), ("GTMS_STA_SIGN_FAILURE", "attention"), ("GTMS_SIGNED", "delivered"), ("ODD", None), (None, None)):
            self.assertEqual(ali.stage(code), stage, code)
        at = 1798459200000      # 2026-12-28, 12:00 UTC
        parcel = {"mailNo": "LP00123456789", "globalEtaInfo": {"deliveryMaxTime": at + 3 * 86400000}, "detailList": [
            {"actionCode": "LH_ARRIVE", "time": at, "standerdDesc": "Arrived"}, {"actionCode": "LH_DEPART", "time": at - 86400000, "desc": "Left"}, 5]}
        with mock.patch.object(d.kit, "request_json", return_value={"module": [parcel]}):
            item = ali.parse(ali.look_up("LP00123456789"))
        self.assertEqual((item["stage"], item["changed"], item["expected"]["date"]), ("transit", "2026-12-28", "2026-12-31"))
        self.assertEqual([h["text"] for h in item["history"]], ["Left", "Arrived"])
        with mock.patch.object(d.kit, "request_json", return_value={"module": [{**parcel, "detailList": []}]}), self.assertRaises(d.kit.NotFound):
            ali.look_up("LP00123456789")

    def test_new_carriers_refuse_odd_answers(self):
        for service, number in (("gls", "5012345678"), ("onebyallegro", "1AM00000000"), ("aliexpress", "LP00123456789")):
            for answer in ({}, [], None, {"tuStatus": [{"tuNo": "other"}]}, {"module": [{"mailNo": "other"}]}, {"status": "x"}):
                with mock.patch.object(d.kit, "request_json", return_value=answer), self.assertRaises(d.kit.ServiceError):
                    d.SERVICES[service].look_up(number)

    def test_a_number_used_again_goes_to_the_carrier_still_bringing_it(self):
        def carrier(stage):
            return mock.Mock(look_up=mock.Mock(return_value={}), parse=mock.Mock(return_value={"stage": stage}))
        failing = mock.Mock(look_up=mock.Mock(side_effect=d.kit.ServiceError("down")))
        owners = [("a", "1"), ("b", "1")]
        for a, b, owner in ((carrier("delivered"), carrier("transit"), "b"), (carrier("delivered"), failing, "a"), (failing, carrier("transit"), "b")):
            with mock.patch.dict(d.PARCELS, {"a": a, "b": b}):
                self.assertEqual(d.owner_of(owners), (owner, "1"))
        with mock.patch.dict(d.PARCELS, {"a": failing, "b": failing}), self.assertRaises(d.kit.ServiceError):
            d.owner_of(owners)

    def test_carriers_sharing_a_format(self):
        def services(text):
            return [sorted(s for s, _ in owners) for _, owners in d.numbers_in(text)]
        self.assertEqual(services("5012345678"), [["gls", "zasilkovna"]])
        self.assertEqual(services("05012345678"), [["gls"]])
        self.assertEqual(services("https://gls-group.eu/CZ/en/parcel-tracking?match=5012345678"), [["gls"]])
        self.assertEqual(services("RR123456789CZ"), [["balikovna"]])
        self.assertEqual(services("RR123456789CN"), [["aliexpress", "balikovna"]])
        self.assertEqual(services("LP00123456789012 and 1AM00000000"), [["aliexpress"], ["onebyallegro"]])

    def test_numbers_in_copied_text(self):
        def find(text):
            return {owners[0][1]: name for name, owners in d.numbers_in(text)}
        self.assertEqual(find("DR1234567890E"), {"DR1234567890E": ""})
        self.assertEqual(find("https://www.balikovna.cz/en/trace-package/-/balik/DR1234567890E"), {"DR1234567890E": ""})
        self.assertEqual(find("https://tracking.packeta.com/en/Z1234567890"), {"Z1234567890": ""})
        self.assertEqual(find("Z 123 4567 890 and RR123456789CZ"), {"Z1234567890": "", "RR123456789CZ": ""})
        self.assertEqual(find(" 1234567890\n"), {"Z1234567890": ""})
        self.assertEqual(find("SENDER\tNUMBER\nIKEA\tDR1234567890E\t-\n"), {"DR1234567890E": "IKEA"})
        self.assertEqual(find("Parcel number:\nDR1234567890E, XDR1234567890E"), {"DR1234567890E": ""})
        self.assertEqual(find("call 1234567890 or AZ12345678901"), {})


class Files(unittest.TestCase):
    ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")

    def test_languages_have_the_same_strings(self):
        import glob, json
        files = {f: json.load(open(f)) for f in glob.glob(os.path.join(self.ROOT, "i18n", "*.json"))}
        english = next(v for f, v in files.items() if f.endswith("en.json"))
        for file, strings in files.items():
            self.assertEqual(set(strings), set(english), file)

    def test_manifest(self):
        import json
        manifest = json.load(open(os.path.join(self.ROOT, "manifest.json")))
        widget = open(os.path.join(self.ROOT, manifest["entryPoints"]["barWidget"])).read()
        self.assertIn(f'moduleName: "{manifest["id"]}"', widget)


class SignIn(unittest.TestCase):
    """The real browser, unseen, against a site on this computer.

    Slow: nobody closes an unseen window, and Chrome saves cookies only every
    30 seconds until it is closed properly.
    """

    def run_site(self, cookie, seconds, stored=None):
        import http.server, threading
        class Site(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                if cookie:
                    self.send_header("Set-Cookie", f"tok={cookie}; Max-Age=3600")
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                if stored and self.path == "/":
                    self.wfile.write(f"<script>localStorage.refresh = '{stored}'</script>".encode())
            def log_message(self, *args): pass
        server = http.server.HTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        hidden = os.path.join(TMP, "hidden-browser")
        with open(hidden, "w") as file:
            file.write('#!/bin/bash\nexec google-chrome-stable --headless=new "$@"\n')
        os.chmod(hidden, 0o755)
        address = f"http://127.0.0.1:{server.server_port}/"
        site = type("Site", (d.kit.Orders,), {"DOMAIN": "127.0.0.1", "SIGN_IN": address, "COOKIE": "tok",
                                 "STORAGE": (address + "robots.txt", "refresh") if stored else None, "usable": staticmethod(lambda t: t == "good")})
        os.makedirs(d.kit.RUN_DIR, exist_ok=True)
        with mock.patch.object(d.kit, "BROWSERS", (hidden,)), mock.patch.object(d.kit, "SIGN_IN_SECONDS", seconds):
            try:
                return d.kit.sign_in(site)
            finally:
                self.assertEqual([n for n in os.listdir(d.kit.RUN_DIR) if n.startswith("sign-in-")], [])

    @unittest.skipUnless(d.shutil.which("google-chrome-stable"), "needs Chrome")
    def test_reads_session_and_cleans_up(self):
        self.assertEqual(self.run_site("%22good%22", 55), "good")

    @unittest.skipUnless(d.shutil.which("google-chrome-stable"), "needs Chrome")
    def test_window_closes_by_itself(self):
        started = d.time.monotonic()
        self.run_site("good", 90)
        self.assertLess(d.time.monotonic() - started, 55)

    @unittest.skipUnless(d.shutil.which("google-chrome-stable"), "needs Chrome")
    def test_reads_local_storage(self):
        self.assertEqual(self.run_site("visitor", 55, stored="good"), "good")

    def test_gives_up_without_sign_in(self):
        with self.assertRaises(d.kit.AuthError):
            self.run_site("visitor", 55)


unittest.main()
