<p align="center"><img src="custom_components/kilowatch/brand/icon.png" alt="Kilowatch icon" width="128"></p>

# Kilowatch for Home Assistant (unofficial)

See your car's charging in Home Assistant, using [Kilowatch](https://github.com/zpoon/gen5w-kilowatch),
the EV charging dashboard for Hyundai/Kia Gen5W head units made by
[Nicholas Torkos (zpoon)](https://github.com/zpoon). Integration by Nodiaque.

> **AI-written:** this integration and its documentation were written by an AI (Claude). See the [AI declaration](AI-DECLARATION.md).

Not made or endorsed by the Kilowatch project. Please report problems with the integration [here](https://github.com/nodiaque/kilowatch-homeassistant/issues), not there.
If Kilowatch helps you, you can [support its author](https://github.com/sponsors/zpoon).

## Prerequisites
A car with Kilowatch installed on its head unit, connected to your home Wi-Fi.

<!-- ha-marketplace:exclude-start -->
## Installation

### One click
[![Open in Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=nodiaque&repository=kilowatch-homeassistant&category=integration)

1. Click the button. If Home Assistant doesn't know the repository yet, it offers to add it.
2. Download **Kilowatch (unofficial)** and restart Home Assistant.

### Marketplace or HACS (custom repository)
1. Add `https://github.com/nodiaque/kilowatch-homeassistant` as a custom repository of type *Integration*.
2. Download **Kilowatch (unofficial)** and restart Home Assistant.

### Manual
Copy `custom_components/kilowatch` into `config/custom_components` and restart Home Assistant.

To switch from a manual install to one of the options above, download it there and restart. Keep the Kilowatch entry under **Devices & services**: it holds the link to your car.
<!-- ha-marketplace:exclude-end -->

The icon shows from Home Assistant 2026.3.

## Configuration
Go to **Settings > Devices & services > Add integration**, choose **Kilowatch (unofficial)**, then how to connect.

| | Be the Kilowatch server | Connect to your server | MQTT |
|---|---|---|---|
| Stop and resume charging | Yes | Yes | No |
| Last drive sensors | Yes | No | Yes |
| Backups in Home Assistant | Yes | No | No |
| Needs | Only Home Assistant | The Kilowatch server | An MQTT broker |

### Be the Kilowatch server
Home Assistant shows an address and a code. In the car, go to **Settings > Remote access > Your server > Link**, type the whole address including `/api/kilowatch`, then the code. Press **Submit** in Home Assistant.

- Use a local `http://` address. HTTPS from the head unit is untested.
- In Docker without host networking, the address shown may be wrong: use the host's IP.
- The car links to one server at a time. Unlinking it from a Kilowatch server deletes its sessions and drives on that server.

### Connect to your server
Enter the server's address, user name (or email) and password. Home Assistant checks every 30 seconds.

### MQTT
Set up MQTT as in the [Kilowatch guide](https://github.com/zpoon/gen5w-kilowatch/blob/main/docs/home-assistant.md).
The car also announces its own sensors: disable the **Kilowatch** device under the MQTT integration to avoid duplicates.

## Supported functionality
- **Sensors:** battery, charging state and power, range, limits, temperatures, energy, costs, drives and more.
- **Binary sensors:** plugged in, charging, battery conditioning, charge port door.
- **Button:** reads **Stop charging** or **Resume charging**. It is unavailable unless the car last reported being plugged in and either charging or stopped.
- **Kilowatch page** (Home Assistant as the server, administrators only): the car's backups, to download or delete.

To allow stop and resume, switch on both in the car: **Remote access > Page for your phone > Let the page stop a charge** and **Changing settings > Let Kilowatch change charge settings**.

## Data updates
The car sends while its head unit is awake and on Wi-Fi: every minute, or every 20 seconds while charging.

## Known limitations
- A sleeping head unit can't be woken. Values are the last ones received, and a stop or resume waits for the next check-in, for up to 12 hours.
- Charge limits, preconditioning and smart charging can't be changed from Home Assistant.
- Past sessions and drives are stored but not shown on the Kilowatch page.

## Troubleshooting
- **The car says it couldn't reach the server:** check that it is on the same network and that the address includes `/api/kilowatch`.
- **The button is greyed out:** check the two switches in the car, and that the car is plugged in.
- **Reporting a problem:** open an [issue](https://github.com/nodiaque/kilowatch-homeassistant/issues) with the log. Remove addresses and place names first.

<!-- ha-marketplace:exclude-start -->
## Removal
Delete the integration under **Settings > Devices & services**, remove it, and restart. Backups stay in `config/kilowatch_backups/` until you delete them. A car linked to Home Assistant should be unlinked in Kilowatch.

## License
[AGPL-3.0](LICENSE), as Kilowatch. See [NOTICE](NOTICE.md).
<!-- ha-marketplace:exclude-end -->
