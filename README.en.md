# AlphaESS Wallbox Bridge for Home Assistant

[![Stable release](https://img.shields.io/github/v/release/wfa001/SMILE-EVCT11?label=Release)](https://github.com/wfa001/SMILE-EVCT11/releases/latest)
[![MIT license](https://img.shields.io/github/license/wfa001/SMILE-EVCT11)](LICENSE)
[![Automated code tests](https://github.com/wfa001/SMILE-EVCT11/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/wfa001/SMILE-EVCT11/actions/workflows/validate.yml)

**Home Assistant custom integration for AlphaESS SMILE EV chargers, installed through HACS.** Monitor charging power, charging status and energy; select the wallbox's PV charging modes and schedules from an automatically generated dashboard.

Supports the AlphaESS customer portal profiles **G1T** and **G2T**, including **SMILE-EVCT11** and **SMILE-G3-EVCT11/S**. This community project is not an official AlphaESS integration.

[Deutsche Anleitung](README.md) · [Documentation index (German)](docs/README.md) · [Stable release](https://github.com/wfa001/SMILE-EVCT11/releases/latest) · [All releases / prereleases](https://github.com/wfa001/SMILE-EVCT11/releases)

## Quick start

1. Open **HACS → ⋮ → Custom repositories**.
2. Add `https://github.com/wfa001/SMILE-EVCT11` with type **Integration**.
3. Download **AlphaESS Wallbox Bridge** and restart Home Assistant.
4. Go to **Settings → Devices & services → Add integration** and search for **AlphaESS Wallbox Bridge**.
5. Sign in with the AlphaESS customer account. From **prerelease 0.6.1.3**, email/username and password are enough for automatic device discovery; keep the optional manual serial assignment disabled unless troubleshooting.
6. Open **Wallbox Bridge** in the sidebar. No dashboard YAML import is required.

For an update, keep the existing integration entry and restart Home Assistant. If authentication has already been paused, submit the current credentials once through the existing entry's reauthentication flow. Do not delete the entry just because the inverter was replaced.

The documentation covers features through prerelease 0.6.1.3. Earlier releases differ. Check the installed version in HACS; the Home Assistant integration dialog may still show manifest version `0.6.1`. Code on `main` and the selected HACS release need not be identical.

## Dashboard preview

<img src="docs/assets/screenshots/dashboard-wallbox.png" alt="AlphaESS Wallbox Bridge dashboard in Home Assistant with charging power, energy and G2T controls" width="900">

Original G2T example with scheduled charging selected. Manual start/stop controls are intentionally not shown in that mode. [More screenshots: history, schedules and device page](docs/screenshots.md).

## Features and limits

- Charging power/status, daily energy, schedules, device settings and a charging history dashboard.
- AlphaESS PV surplus / ECO modes and custom-current charging, using the manufacturer's own charging logic.
- G2T start/stop only with **Manual** charging selected and a suitable live status.
- G1T daily energy can use the site's energy balance only when the site has exactly one unambiguously assigned wallbox. No estimated session energy or software phase switching for G1T.
- G2T session energy and a retained last-charge value, including later corrections after charging ends.
- Automatic discovery across sites/inverters and reassignment of the same wallbox after inverter replacement from 0.6.1.3. Multiple-device scenarios are simulated in tests; no multi-device hardware setup has been tested.
- Optional managed dashboard and export as an independent dashboard template. No additional dashboard-card installation is required; the diagnostics download card is bundled.
- Up to 24 hours of local diagnostic recording, a ZIP download with progress, and removal/masking/pseudonymization of known sensitive fields. Operational times and energy values remain available; review before sharing publicly.

**This is a cloud integration using the AlphaESS customer portal API.** It does not provide a local Modbus/OCPP channel, does not use AlphaESS OpenAPI for this connection, and cannot guarantee a stop command during internet/cloud failure. It does not include active charging automations or claim ready-made evcc compatibility. OBC phase selection is a requested setting, not a measurement of active phases.

## Help

- [Installation and updates](docs/installation.md)
- [Dashboard, charging modes and automation feedback](docs/bedienung.md)
- [Troubleshooting and diagnostic ZIP](docs/diagnose.md)
- [Technical details and test coverage](docs/technik.md)
- [User support: Storion4you forum](https://www.storion4you.de/thread/2020-alphaess-wallbox-bridge-f%C3%BCr-home-assistant-vorstellung/) — describe the problem in the project thread; share a diagnostic ZIP privately with the responding support person after agreeing how to send it. Do not post passwords or temporary download links.
- [Report a reproducible software bug or suggest a feature](https://github.com/wfa001/SMILE-EVCT11/issues/new/choose) — English reports are welcome.
- [Contributing](CONTRIBUTING.md)

Community project by **wfa001 / Wolfgang**, with G2T extensions initiated and practically tested by **Kavino** from the [Storion4you community](https://www.storion4you.de/thread/2020-alphaess-wallbox-bridge-f%C3%BCr-home-assistant-vorstellung/). [MIT license](LICENSE) · [Project attribution](README.md#projekt-und-lizenz).
