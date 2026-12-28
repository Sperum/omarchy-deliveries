# Contributing

## Layout

- `bin/deliveries`: everything that talks to a service. Python, standard library only. Prints JSON.
- `view/`: the bar widget and its card, in QML. It only shows what the helper prints.
- `i18n/`: one file per language.
- `tests/test_deliveries.py`: no network and no keyring.

## Tests

```bash
python3 tests/test_deliveries.py Parsing Polling Parcels Files    # and the other quick classes
python3 tests/test_deliveries.py SignIn                           # needs Google Chrome, about 2 minutes
omarchy plugin validate .
```

Quickshell caches QML: after an edit, restart the shell to see it on the bar, or use `omarchy agent look plugin .`.

## Add a service

- **Parcels by number**: add a class based on `Parcels` in `bin/deliveries` with `look_up` and `parse`, and list it in `TRACKERS`. Its number format must not clash with another carrier's.
- **Orders behind a sign-in**: add a class like `Foodora`, and list it in `PROVIDERS`.
- Then add its name to `services` and its colour to `brandOf` in `view/BarWidget.qml`.

Please keep to these rules:

- Fixed HTTPS addresses, and only the signed-in person's own deliveries.
- Do not get around a robot check or any other protection.
- Treat every answer as untrusted: pass text through `clean`, and check numbers and dates.
- Use invented data in tests, issues and screenshots. Never post a session, an address or a real parcel number. `bin/deliveries shape <service>` describes an answer without its personal values.

## Add a language

Copy `i18n/en.json` to the language's code, such as `de.json`, and translate the values. Every file must have the same keys.
