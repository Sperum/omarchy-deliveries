# Changelog

## 1.6.1 – 2027-01-02

- Foodora ends its session an hour after each sign-in. With `hideWhenIdle`, that no longer brings the icon back unless a Foodora order is under way.
- An order whose session ended leaves the card an hour after it was last seen, instead of staying.

## 1.6.0 – 2026-12-28

- Follows parcels from GLS, One by Allegro (formerly WE|DO) and AliExpress (Cainiao), by number and without an account.
- When several carriers know the same number, the one still bringing the parcel is chosen.

## 1.5.0 – 2026-12-28

- Follows Glovo orders. Written from what two open source projects describe, and not yet tried with a real order.
- Each service is now one file in `services/`, found by itself. Adding a carrier such as DHL needs no other change.
- Several carriers can share a number format: each is asked in turn.
- A service that fails can no longer hide the others.

## 1.4.0 – 2026-12-28

First release of this fork of [Glovo Tracker](https://github.com/Carloj005/omarchy-glovo-tracker) 1.2.0.

- Follows several services at once: Wolt, Foodora (Czechia), Balíkovna / Czech Post and Zásilkovna / Packeta.
- Signs in through a separate browser window that closes by itself, with sessions kept in the desktop keyring.
- Adds parcels by copied number or link, with their history and pickup point.
- Notifies at each step, and when an arrival time changes.
- English, French and Czech.
- Glovo support, phone sync, demo mode and sounds are not part of this fork.
