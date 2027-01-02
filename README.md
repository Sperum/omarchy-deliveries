# Deliveries for Omarchy

Follow your food orders and parcels from the Omarchy bar: when they arrive, how far away the courier is, and which step they have reached.

![A food order on its way, and a parcel in transit](preview.png)

> **A fork of [Glovo Tracker](https://github.com/Carloj005/omarchy-glovo-tracker) by [Carloj005](https://github.com/Carloj005).**
> The idea and the look of the popup come from there. The code was rewritten to follow several services at once, each in a file of its own. If you only use Glovo, the original does more for it, such as following an order from phone notifications.

## Services

| Service | What it follows | How it connects |
|---|---|---|
| Wolt | Food orders | Sign in, in a browser window |
| Foodora (Czechia) | Food orders | Sign in, in a browser window |
| Glovo (not yet tried with a real order) | Food orders | Sign in, in a browser window |
| Balíkovna / Czech Post | Parcels | Parcel number, no account |
| Zásilkovna / Packeta | Parcels | Parcel number, no account |
| GLS | Parcels | Parcel number, no account |
| One by Allegro (formerly WE\|DO) | Parcels | Parcel number, no account |
| AliExpress, Temu and others, by Cainiao | Parcels | Parcel number, no account |

Yours is missing? [Adding one](CONTRIBUTING.md#add-a-service) takes a single Python file.

PPL, DPD, FedEx, UPS and DHL Express are left out: a parcel number is not enough there. Their tracking needs an API key or an account, or turns programs away.

## Features

- **Bar**: minutes left, in the service's own colour.
- **Food orders**: arrival window, step, courier and distance when the service gives them, a sketch of the route, and the items.
- **Parcels**: current step, history, pickup point and last day to collect it.
- **Notifications** at each step, when a courier is close, and when an arrival time moves by 5 minutes or more.
- **Languages**: English, French and Czech, following the language picked in Omarchy.

## Install

```bash
omarchy plugin add https://github.com/Sperum/omarchy-deliveries --enable
```

### Dependencies

- Python 3 (standard library only)
- `secret-tool` (libsecret) and a desktop keyring, for Wolt, Foodora and Glovo
- Google Chrome, Chromium, Brave, Vivaldi or Edge, to sign in to them
- `wl-paste` (wl-clipboard), to add a copied parcel number

No administrator rights are needed.

## Use

| Action | How |
|---|---|
| Open or close the card | Left-click the icon |
| Check again now | Right-click or middle-click the icon |
| Services and parcels | Gear icon in the card |

**Wolt, Foodora and Glovo**: open the gear and click **Connect**. A separate browser window opens; sign in there. It closes by itself once the session is saved, which can take up to about 30 seconds.

Foodora ends its session after an hour, and renewing it is behind a robot check. Sign in again when you order, from the card or with `bin/deliveries connect foodora`: an order placed without a session is not followed.

**Parcels**: copy a number (`DR1234567890E`, `Z1234567890`, `LP00123456789012`) or a tracking link, open the gear and click **Add copied number**. The carrier is recognised from the number. A delivered parcel leaves the list after a day or two.

### Settings

| Setting | Default | |
|---|---|---|
| `autoRefresh` | on | Check connected services in the background |
| `notifications` | on | Notify at each step |
| `timeNotifications` | on | Notify when the arrival time changes |
| `hideWhenIdle` | off | Hide the icon when nothing is on its way. An ended Foodora session does not show it either |

```bash
omarchy bar set io.github.sperum.deliveries hideWhenIdle true --json
```

### Command line

From the plugin folder, `~/.config/omarchy/plugins/io.github.sperum.deliveries`:

```bash
bin/deliveries poll                               # deliveries in progress, as JSON
bin/deliveries track DR1234567890E "Book shop"    # follow a parcel, with a name
bin/deliveries untrack DR1234567890E
bin/deliveries connect foodora
bin/deliveries disconnect foodora
```

## Network and privacy

Nothing is contacted until you connect a service or add a parcel. After that, each service is asked only about your own deliveries:

| Service | Hosts | How often |
|---|---|---|
| Wolt | `wolt.com` subdomains | Every 2 minutes; every 30 seconds with an order in progress, 15 with a courier on the way |
| Foodora | `cz.fd-api.com`, and `www.foodora.cz` to sign in | The same |
| Glovo | `api.glovoapp.com`, and `glovoapp.com` to sign in | The same |
| Balíkovna | `b2c.cpost.cz` | Every 30 minutes |
| Zásilkovna | `tracking.packeta.com` | Every 30 minutes |
| GLS | `gls-group.eu` | Every 30 minutes |
| One by Allegro | `edge.onedelivery.cz` | Every 30 minutes |
| AliExpress | `global.cainiao.com` | Every 30 minutes |

Several carriers use the same number formats. When you add a parcel, its number is sent to each carrier it could belong to, until one knows it.

Turning `autoRefresh` off stops the background checks; the card still refreshes when you open it.

- Sessions are kept in the desktop keyring. They are never printed, logged or put on a command line.
- The sign-in window uses its own browser profile, never your everyday one. Foodora's is kept so that signing in again is quicker; the others are deleted.
- Parcel numbers are kept in `~/.local/state/omarchy/deliveries-parcels.json`, readable only by you.
- The plugin sends no statistics, and nothing to its author.
- Text from the services is shown as plain text and limited in length.

## Limits

- **Not affiliated** with Wolt, Foodora, Czech Post, Packeta, GLS, Allegro, Cainiao or Glovo. Their names belong to their owners.
- The plugin uses the services behind their own websites, which are not documented for this use. They can change or stop working without notice, and their terms of use apply to you.
- Foodora works for Czechia only.
- Following a real courier has been seen working with Foodora. A live Wolt order, a real parcel from Zásilkovna, GLS, One by Allegro or AliExpress, and anything on Glovo have not been tried yet: [reports are welcome](https://github.com/Sperum/omarchy-deliveries/issues).
- Zásilkovna does not say when a parcel is out for delivery. Balíkovna writes its history in English or Czech only, One by Allegro and AliExpress in English. GLS gives its history only with a postcode, so the card shows the current step alone.

## Remove

Disconnect first, so the sessions leave the keyring:

```bash
cd ~/.config/omarchy/plugins/io.github.sperum.deliveries
bin/deliveries disconnect wolt
bin/deliveries disconnect foodora
bin/deliveries disconnect glovo
omarchy plugin remove io.github.sperum.deliveries
rm -rf ~/.local/state/omarchy/deliveries-browser ~/.local/state/omarchy/deliveries-{connected,parcels}.json
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the tests, and for adding a service or a language. Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Credits

- [Glovo Tracker](https://github.com/Carloj005/omarchy-glovo-tracker) by Carloj005, the project this one is forked from.
- [ha-glovo](https://github.com/ClusterM/ha-glovo) by ClusterM, whose notes explain Glovo's answers. No code was taken from it.
- [universal-parcel-scraper](https://github.com/plhery/universal-parcel-scraper) and [ha-ceska-posta](https://github.com/ha-parcel-integrations/ha-ceska-posta), whose notes explain the carriers' status codes; for AliExpress, [ha-parcel-integrations](https://github.com/ha-parcel-integrations).

## License

[MIT](LICENSE), as the original.
