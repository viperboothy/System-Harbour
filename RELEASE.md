# System Harbour v1.9.0-beta.38

Check **Overview** on the dashboard for the most urgent issues. Open **System health** for recommendations based on your cooling readings, GPU status, RAM lighting and drive health. Reading a recommendation does not change settings or start a test.

Extract the entire SteamOS ZIP in Desktop Mode. Open **Install System Harbour**, then **Run System Harbour**.

## Updating from the app

Install beta.38 once using the ZIP. For later published builds, open **Settings → Updates → Check for updates**. Review the release notes and choose **Download and verify**. Stop all tests, verify factory cooling and close any GPU administrator session. Save your work, confirm and choose **Install and restart**.

The app checks GitHub’s SHA-256 digest and the package contents. It saves a rollback copy and keeps your profiles. Only published SteamOS releases, including betas, are offered. A GitHub push alone does not trigger an update.

## If GPU fan control is unavailable

If System Harbour reports that an AMD driver setting was saved after startup, save your work, restart SteamOS and check **GPU fan control** again. If the setting still has no effect after restarting, review the GPU diagnostics. An enabled driver option alone does not guarantee fan control support.

After stopping a supervised profile or resetting cooling, verify that factory cooling has resumed before putting the GPU under load. A fan speed reading alone cannot confirm the active cooling mode.

## Restore RAM lighting

Open **Settings → Lighting → Automatic RGB setup**. Choose **Repair RAM RGB** or **Set up RGB automatically**. Review the access request and save your work before approving a live hardware scan. Check for both modules in the device list. A saved **Off** setting remains **Off**.

If both modules already work, **Keep RAM access after restart** can save the permission without running another scan.

The desktop administrator prompt authorises a persistent udev rule for one matching motherboard adapter. Other apps in the active local session can read and write to all devices on that bus. To revoke the rule, use **Remove RAM access** and restart the computer. Do this before uninstalling or rolling back if you want to remove the rule.

See the [compatibility matrix](Application%20Files/COMPATIBILITY.md) for the exact hardware match. This beta still needs native SteamOS testing of the repair, restart behaviour and physical LED response.
