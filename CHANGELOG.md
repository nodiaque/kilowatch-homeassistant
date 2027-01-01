# Changelog

## 0.4.2

- With more than one car linked to Home Assistant, each car now has its own backups: forgetting the drives on one car, or the limit of 14 backups, no longer touches another car's.
- Backups made before this version stay where they are. They are no longer cleaned up automatically, so delete them on the Kilowatch page when you don't need them.
- When a Kilowatch server rejects the password, Home Assistant stops trying it until you sign in again.

## 0.4.1

- The integration is now named Kilowatch.
- One-click install button in the documentation.

## 0.4.0

First public version.

- Three ways to connect: Home Assistant as the Kilowatch server, your own Kilowatch server, or MQTT.
- One button to stop or resume charging.
- A Kilowatch page to download or delete the car's backups.
