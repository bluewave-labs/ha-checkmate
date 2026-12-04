# Checkmate for Home Assistant

Shows your [Checkmate](https://checkmate.so) monitors in Home Assistant, so you can put
them on dashboards and use them in automations. For example, turn a light red when the
NAS goes down, or send a phone notification when your website stops answering.

![A Home Assistant dashboard with three Checkmate monitors, Website, API and Home NAS, showing status, uptime and response time; Home NAS is down](https://raw.githubusercontent.com/bluewave-labs/ha-checkmate/main/docs/dashboard.png)

*An example dashboard built from the integration's entities. The integration adds the
entities; you arrange the cards yourself.*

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
- A Checkmate instance with API keys (the first release after 4.1.0) that Home Assistant
  can reach.
- A read-only Checkmate API key.

## Installation

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=bluewave-labs&repository=ha-checkmate&category=integration)

Or, in Home Assistant, go to **Settings** > **Marketplace**, select **Add from link** and
enter `bluewave-labs/ha-checkmate`. Install **Checkmate** and restart Home Assistant.

## Setup

1. Go to **Settings** > **Devices & services** > **Add integration** and select
   **Checkmate**.
2. Enter the address of your Checkmate instance, for example
   `https://checkmate.example.com`.
3. Paste a Checkmate API key. To create one, open **Settings** > **API keys** in
   Checkmate, select **Create** and choose **Read-only**. Checkmate shows the key once.
   It starts with `ckm_`.
4. Leave **Verify SSL certificate** on, unless your instance uses a self-signed
   certificate.

Each Checkmate team can be added once. If Checkmate later rejects the key, for example
because it was deleted, Home Assistant asks you for a new one from the same team.

## Data updates

The integration asks Checkmate for the state of every monitor once a minute, in one
request to `/api/v1/monitors/team/status`.

## Development

```shell
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -r requirements_test.txt
.venv/bin/python -m pytest
```

## License

The code is MIT licensed, see [LICENSE](LICENSE).

The icon in `custom_components/checkmate/brand/` is Checkmate's logo. Its king silhouette
is adapted from [Cburnett's chess set](https://commons.wikimedia.org/wiki/Category:SVG_chess_pieces)
on Wikimedia Commons, licensed [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).
