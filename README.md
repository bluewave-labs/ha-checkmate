# Checkmate for Home Assistant

Shows your [Checkmate](https://checkmate.so) monitors in Home Assistant, so you can put
them on dashboards and use them in automations. For example, turn a light red when the
NAS goes down, or send a phone notification when your website stops answering.

Each Checkmate monitor becomes a Home Assistant device with these entities:

| Entity | Type | What it shows |
| --- | --- | --- |
| Status | Sensor | `up`, `down`, `paused`, `initializing`, `maintenance` or `threshold breached` |
| Connectivity | Binary sensor | On when the monitor is up, off when it is down. Unknown while it is paused, initializing or in maintenance, so a planned pause doesn't trigger "down" automations. |
| Response time | Sensor | Response time of the latest check, in milliseconds |
| Uptime | Sensor | Uptime percentage since the monitor was created |

Monitors you add in Checkmate show up in Home Assistant within a minute. Monitors you
delete become unavailable; remove their devices from Home Assistant by hand.

## Requirements

- Home Assistant 2026.10 or later.
- A Checkmate instance that Home Assistant can reach, and an API key for it.

## Installation

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=bluewave-labs&repository=ha-checkmate&category=integration)

Or, in Home Assistant, go to **Settings** > **Marketplace**, select **Add from link** and
enter `bluewave-labs/ha-checkmate`. Install **Checkmate** and restart Home Assistant.

## Setup

1. Go to **Settings** > **Devices & services** > **Add integration** and select
   **Checkmate**.
2. Enter the address of your Checkmate instance, for example
   `https://checkmate.example.com`.
3. Paste an API key from Checkmate.
4. Leave **Verify SSL certificate** on, unless your instance uses a self-signed
   certificate.

If Checkmate later rejects the key, Home Assistant asks you for a new one.

## Data updates

The integration asks Checkmate for the state of every monitor once a minute.

## Development

```shell
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -r requirements_test.txt
.venv/bin/python -m pytest
```

Until Checkmate ships API keys, the login token from `POST /api/v1/auth/login` works in
the API key field.

## License

The code is MIT licensed, see [LICENSE](LICENSE).

The icon in `custom_components/checkmate/brand/` is Checkmate's logo. Its king silhouette
is adapted from [Cburnett's chess set](https://commons.wikimedia.org/wiki/Category:SVG_chess_pieces)
on Wikimedia Commons, licensed [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).
