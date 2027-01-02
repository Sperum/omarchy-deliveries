# Contributing

## Layout

- `services/`: one file per service.
- `lib/kit.py`: what the services share: requests, safe parsing, keyring, sign-in window.
- `bin/deliveries`: the helper the widget runs. Finds the services, polls them, decides what to notify about, and prints JSON.
- All Python uses the standard library only.
- `widget/`: the bar widget and its card, in QML. It only shows what the helper prints.
- `i18n/`: one file per language.
- `tests/test_deliveries.py`: no network and no keyring.

## Tests

```bash
python3 tests/test_deliveries.py Parsing Polling Parcels Files    # and the other quick classes
python3 tests/test_deliveries.py SignIn                           # needs Google Chrome, about 3 minutes
omarchy plugin validate .
```

Quickshell caches QML: after an edit, restart the shell to see it on the bar, or use `omarchy agent look plugin .`.

## Add a service

One file in `services/` is one service. Its name is the service's id, and the bar, the card and the notifications find it by themselves: nothing else needs editing. A file that fails to load is left out without breaking the others.

### Parcels by number

For a carrier such as DHL, `services/dhl.py` could look like this. The address and the field names are invented: look up the real ones.

```python
"""DHL parcels."""
import urllib.parse

import kit


class Service(kit.Parcels):
    name = "DHL"
    COLORS = ("#ffcc00", "#d40511")     # on a dark background, on a light one
    NUMBER = r"\d{10}"                  # what a whole number looks like
    ALONE = r"\d{10}"                   # digits only: counts when nothing else was copied
    PAGE = "https://www.example.com/track/"
    URL = "https://api.example.com/shipments?"
    STAGES = {"pre-transit": "registered", "transit": "transit", "delivered": "delivered", "failure": "attention"}

    @classmethod
    def look_up(cls, number):
        answer = kit.request_json(cls.URL + urllib.parse.urlencode({"number": number}), cls.HEADERS)
        shipments = kit.dig(answer, "shipments")
        if not isinstance(shipments, list):
            raise kit.ServiceError("unexpected tracking answer")
        if not shipments:
            raise kit.NotFound("unknown parcel")
        return shipments[0]

    @classmethod
    def parse(cls, answer):
        status = str(kit.dig(answer, "status", "statusCode"))
        return {"stage": cls.STAGES.get(status, "unknown"),
                "note": kit.clean(kit.dig(answer, "status", "description")),
                "changed": kit.day(kit.dig(answer, "status", "timestamp"))}
```

Carriers may share a number format: each is asked in turn until one knows the parcel. `services/zasilkovna.py` is a complete example, with a history and a pickup point.

If a carrier's official service needs a personal key, do not put one in the code.

### Orders behind a sign-in

Base the class on `kit.Orders`: give `DOMAIN`, `SIGN_IN` and `COOKIE`, then write `connect(token)` and `poll(followed)`. The window, the keyring and the notifications are taken care of. `services/foodora.py` reads its session from a cookie, `services/glovo.py` from the site's local storage. Set `SHORT_SESSION` when the session cannot be renewed and ends soon after each sign-in.

`lib/kit.py` lists the stages and every field a service may return, in `blank()`. Leave out what the service does not say.

### Try it

```bash
bin/deliveries init                       # your service should be listed; errors are printed
bin/deliveries track 1234567890           # or: connect <service>
bin/deliveries poll now
```

Add a few tests with invented answers, and a line in the README's tables.

### Rules

- Fixed HTTPS addresses, and only the signed-in person's own deliveries.
- Do not get around a robot check or any other protection.
- Treat every answer as untrusted: pass text through `clean`, and check numbers and dates.
- Use invented data in tests, issues and screenshots. Never post a session, an address or a real parcel number. `bin/deliveries shape <service>` describes an answer without its personal values.

## Add a language

Copy `i18n/en.json` to the language's code, such as `de.json`, and translate the values. Every file must have the same keys.
