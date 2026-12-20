# Portsmouth Water for Home Assistant

An unofficial Home Assistant custom integration for Portsmouth Water smart meters. It uses the same Kraken API as [the Portsmouth Water customer portal](https://myaccount.portsmouthwater.co.uk).

## Features

- Latest complete daily water usage in **litres or cubic metres** and the date of that reading.
- Latest daily **total cost**, **consumption cost** (with derived unit rates), and **daily standing charge** in GBP from Portsmouth Water's Kraken API.
- Optional **wastewater / sewerage cost** calculation (e.g. for Southern Water's 92.5% return-to-sewer volumetric rate + daily standing charge) included in cost sensors and Energy dashboard statistics.
- Daily and hourly consumption & cost history for Home Assistant's **Energy → Water** dashboard, in the selected unit (with an option to include or exclude standing charges in cost statistics).
- Potential-leak indicator supplied by Portsmouth Water for the latest daily reading.
- Automatic updates every six hours.
- Sign-in through Home Assistant; the integration automatically signs in again when the supplier session expires.

## Requirements

- A Portsmouth Water online account with an active AMI smart meter and daily consumption data.
- Home Assistant with the Recorder integration enabled. Version 0.1.2 was tested on Home Assistant 2026.9.2; older versions have not been verified.
- Internet access to `api.pwl.kraken.tech`.

## Installation with HACS (recommended)

This integration can be installed as a **custom repository** in HACS. It is not yet included in the default HACS catalogue. You need [HACS installed and configured](https://www.hacs.dev/docs/use/) first.

1. Open **HACS** in Home Assistant.
2. Open the **⋮** menu in the top right and select **Custom repositories**.
3. Enter `https://github.com/alexcroox/home-assistant-portsmouth-water` as the repository URL.
4. Choose **Integration** as the type, then click **Add**.
5. Find **Portsmouth Water** in HACS, open it and click **Download**. Select the latest release.
6. Run Home Assistant's configuration check, then restart Home Assistant.
7. Open **Settings → Devices & services → Add integration → Portsmouth Water** and sign in with your Portsmouth Water account.
8. Follow **Show daily usage** below to configure the water dashboard.

These steps follow the [official HACS custom repository instructions](https://www.hacs.dev/docs/faq/custom_repositories/).

## Manual installation

1. Download this repository using **Code → Download ZIP**, then extract it.
2. Locate your Home Assistant configuration directory: the directory containing `configuration.yaml` (usually `/config` on Home Assistant OS).
3. Create a `custom_components` directory inside it if necessary.
4. Copy the repository's entire `custom_components/portsmouth_water` directory into it. The result must look like this, with no extra nested directory:

   ```text
   config/
   ├── configuration.yaml
   └── custom_components/
       └── portsmouth_water/
           ├── __init__.py
           ├── manifest.json
           ├── config_flow.py
           └── ...
   ```

5. Run Home Assistant's configuration check, then restart Home Assistant.
6. Open **Settings → Devices & services → Add integration** and search for **Portsmouth Water**.
7. Enter your Portsmouth Water email and password. If you have multiple accounts, select the account to connect.

No YAML configuration is required. If the integration does not appear, refresh the browser after restarting and check Home Assistant's logs for `portsmouth_water` errors.

## Choose litres or cubic metres

Litres (L) are the default. To change the unit, go to **Settings → Devices & services → Portsmouth Water → Configure** (the options button), choose **Litres (L)** or **Cubic metres (m³)**, and submit. The integration reloads automatically and rebuilds its retained consumption history in the selected unit. Refresh the Energy dashboard if it still shows the previous unit.

The same imported statistic and entity IDs are retained, so the Water consumption source does not need to be added again. If you have separately overridden the sensor's display unit in Home Assistant, that override takes precedence; change it in the sensor settings as well.

## Show daily or hourly usage and cost

1. Open the Energy dashboard's configuration and find **Water consumption**.
2. Add either:
   - **Portsmouth Water \<meter number\> usage** (authoritative daily totals) with **Use an entity tracking the total costs** → **Portsmouth Water \<meter number\> cost**, **or**
   - **Portsmouth Water \<meter number\> hourly usage** (hourly breakdown) with **Use an entity tracking the total costs** → **Portsmouth Water \<meter number\> hourly cost**.
3. Open **Energy → Water** to view daily or hourly usage and cost bars.

Select the imported statistics rather than the **Latest daily usage** / **Latest daily cost** sensors: those sensors show one day's total and are not cumulative meters. You can toggle whether cost statistics include the daily standing charge under **Settings → Devices & services → Portsmouth Water → Configure**.

## How the data works

Daily statistics use actual, complete daily records supplied by Portsmouth Water (excluding estimated readings and incomplete days). Hourly statistics (`HOUR_INTERVAL`) are also imported under separate statistic IDs so you can view hourly breakdowns in the Day view while keeping daily totals authoritative. Portsmouth Water's smart meters upload in periodic batches (typically ~12–24 hours behind real time), so the integration does not provide live flow rate.

The initial import requests the last 30 days of available readings. Imported records are retained in Home Assistant's local storage. Each update rereads that window, deduplicates readings and recalculates totals to incorporate supplier corrections. An outage longer than 30 days can leave a gap; older missing readings are not automatically backfilled.

The potential-leak indicator reflects the supplier's flag on the latest complete daily record. It is not a live leak detector.

## Authentication and privacy

Portsmouth Water currently issues refresh tokens with a fixed lifetime of approximately 30 minutes. Refreshing a token does not extend that lifetime. To keep working across updates and restarts, this integration saves your email, password, account number and refresh token in Home Assistant's configuration entry and signs in automatically when needed. Credentials are stored in Home Assistant's private configuration, not encrypted separately by this integration. Imported consumption records are stored locally. Protect access to Home Assistant's configuration and backups.

Temporary supplier/network failures are retried by Home Assistant without asking for your password. If saved credentials are rejected, Home Assistant will ask you to sign in again. Users upgrading from a token-only version must sign in once to save credentials for automatic sign-in. Do not include credentials, tokens, account numbers or unredacted logs when reporting an issue.

## Updating and removing

To update a HACS installation, back up Home Assistant, download the available update through HACS, run the configuration check and restart. For a manual installation, replace `custom_components/portsmouth_water` with the new version before checking and restarting.

To remove it, delete its entry from **Settings → Devices & services**, remove the Water consumption source from your Energy settings, and then remove the `custom_components/portsmouth_water` directory and restart. Historical Recorder statistics may remain until removed separately through Home Assistant.

## Support

This project is not affiliated with Portsmouth Water or Kraken. Supplier API changes may require updates. Report problems through [GitHub Issues](https://github.com/alexcroox/home-assistant-portsmouth-water/issues), including your Home Assistant version and a redacted error message.

## License

[MIT](LICENSE).
