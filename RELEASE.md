# System Harbour v1.9.0-beta.39

## Make the Kraken screen follow your profiles

1. Under **Settings → Profiles**, select a desktop profile, assign games and enable automatic switching.
2. Tick **Follow profile brightness**. A saved 0% switches the backlight off. Use **Follow saved screen mode** only if you also want to recall a compatible screen. Both options default to off.
3. Launch a game, wait for two matching detection checks and inspect the screen. Close the game and check the desktop brightness. If necessary, use **Retry screen only**. The app can report command acceptance but cannot read back the physical picture.

New images and GIFs still need manual application. Automatic display recall can use coolant or a verified reusable GIF slot where supported. Automatic profile changes leave fan control alone. A stop in OpenRGB also suppresses automatic reconnection for the session until you start or scan again.

## Review system health

Try **Quick view** in Profiles for a compact view of local readings. System health adds a read-only one-minute check and optional local history for workload comparisons. No new fan control is enabled.

Check **Overview** on the dashboard for the most urgent issues. Open **System health** for recommendations based on your cooling readings, GPU status, RAM lighting and drive health. Reading a recommendation does not change settings or start a test.

Extract the entire SteamOS ZIP in Desktop Mode. Open **Install System Harbour**, then **Run System Harbour**.

## Updating from the app

From beta.38 or later, open **Settings → Updates → Check for updates**. Review the release notes and choose **Download and verify**. Stop all tests, verify factory cooling and close any GPU administrator session. Save your work, confirm and choose **Install and restart**.

The app checks GitHub’s SHA-256 digest and the package contents. It saves a rollback copy and keeps your profiles. Only published SteamOS releases, including betas, are offered. A GitHub push alone does not trigger an update.

From beta.39 you can choose **Stable and beta** or **Stable only** and optionally check on startup. For compatible earlier snapshots, open **Settings → Updates → Restore a previous version**. Revoke permanent GPU authorisation before rollback. Back up profiles separately and retain a working ZIP. Older versions may ignore new options.

## If GPU fan control is unavailable

If System Harbour reports that an AMD driver setting was saved after startup, save your work, restart SteamOS and check **GPU fan control** again. If the setting still has no effect after restarting, review the GPU diagnostics. An enabled driver option alone does not guarantee fan control support.

After stopping a supervised profile or resetting cooling, verify that factory cooling has resumed before putting the GPU under load. A fan speed reading alone cannot confirm the active cooling mode.

## Restore RAM lighting

Open **Settings → Lighting → Automatic RGB setup**. Choose **Repair RAM RGB** or **Set up RGB automatically**. Review the access request and save your work before approving a live hardware scan. Check for both modules in the device list. A saved **Off** setting remains **Off**.

If both modules already work, **Keep RAM access after restart** can save the permission without running another scan.

The desktop administrator prompt authorises a persistent udev rule for one matching motherboard adapter. Other apps in the active local session can read and write to all devices on that bus. To revoke the rule, use **Remove RAM access** and restart the computer. Do this before uninstalling or rolling back if you want to remove the rule.

See the [compatibility matrix](Application%20Files/COMPATIBILITY.md) for the exact hardware match. This beta still needs native SteamOS testing of the repair, restart behaviour and physical LED response.
