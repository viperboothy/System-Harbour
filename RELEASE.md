# System Harbour v1.9.0-beta.44

This prerelease includes the beta.40, beta.41, beta.42 and beta.43 development stages. The first run can initialise devices and apply startup settings. Choose an idle time, save work and check for competing controllers. Stop tests and confirm factory cooling before an update. Existing permanent GPU authorisation needs a one-off **Settings → Authorisation → Repair / update** if you want to continue using it. Review the administrator prompt. If unsure, leave control off.

## Check or repair the USB driver

The app update does not install new Python packages, change device permissions or select a new driver by itself. If an existing installation reports missing SMBus methods, check the driver environment separately. The check does not open a hardware bus. OpenRGB RAM controls have their own permissions and SDK.

1. Save your work and profiles, stop hardware tests and verify factory cooling. In **Settings → Diagnostics**, select **Check installed dependencies**. Choose **Open existing repair tools** to see the hardware setup actions.
2. Choose **Update liquidctl** only if you intend to stage a driver. Review the separate prompt. Standard x86-64 SteamOS with CPython 3.14 uses checked PyPI files, a private environment and the OS-provided SMBus and CRC modules. Other platforms use the standard installer and may require build tools. No administrator rights are required for driver setup.
3. If the check fails, keep the working driver. Review network access, available space and SteamOS package compatibility. Avoid dummy modules and do not disable the SteamOS read-only system. Older user environments are left intact.
4. When ready for potential lighting changes, scan again and check the installation. Older software cannot select this new environment. Before rolling back to beta.43 or earlier, check that a previous working installation is available. Fully exit, verify factory cooling and run `bash ~/.local/share/nzxt-rgb-controller/setup.sh previous` to return to legacy driver selection. The managed files stay on disk. Review device selection before applying anything.
5. Generated shell aliases use normal user permissions. The optional legacy sudo fallback refuses home-folder drivers. Use device permissions where appropriate. Inspect any existing aliases separately before use.

## First run and independent lights

1. Extract the SteamOS ZIP in Desktop Mode. Keep both launchers and Application Files together. Open **Install System Harbour**, then **Run System Harbour**. Review dependencies and permissions separately.
2. Check device names, live temperatures and fan readings. If a sensor is absent, leave that control alone. Avoid concurrent controllers. Save a private configuration backup.
3. Under **Settings → Profiles**, duplicate a profile. Review lighting, screen, brightness and cooling inclusion separately. The profile you edit can differ from the active one. Dashboard changes may save to the selected profile. Check the name before editing. Renaming updates assignments. Default is protected.
4. Expand individual lighting. Choose a port or a detected device. Check its preview. **Follow system-wide** uses the shared settings. **Custom** stores the selected target’s settings, including brightness. **Leave unchanged** skips that target. Keep both DIMMs separate if their effects differ. A group action can affect multiple ports.
5. Use the slider or percentage field. Colour scaling can dim a fixed colour when no native level exists. Effects that cannot be dimmed explain the limitation. A saved Off state survives a brightness edit. Check the target again before applying. Undo draft changes or retry just failed targets where available.
6. If a saved profile is damaged, review recovery before accepting. Keep the original copy until the recovered profiles and assignments have been checked. Review automation before enabling it again.

## Startup, detection and temporary overrides

Choose a specific startup profile or follow the desktop choice. Automatic detection normally observes running games and exact application paths. A launcher can keep a rule active after a game closes. Use foreground-only detection where available on X11. Wayland does not expose the required evidence here. Check the recent profile events and manual hold before changing assignments. Resume automatic selection to lift a hold. Quick view supports keyboard navigation and standard browser gamepad input when focused. Native Gaming Mode still needs testing.

## Check a light or the pump screen

Open **Settings → Hardware → Hardware Test Centre** while idle. Start only with a known prior setting. Check the target and expected change. A five-second countdown allows cancellation. The short test uses steady cyan for a light or a temporary brightness change on the LCD. Stop early if needed. The app attempts to restore the last accepted command unless superseded. Observe the actual output. If restoration fails, reapply your known safe setting manually. A lost connection or power interruption can prevent automatic restoration. Never use a light test to infer cooling safety.


## Make the Kraken screen follow your profiles

1. Under **Settings → Profiles**, select a desktop profile, assign games and enable automatic switching.
2. Tick **Follow profile brightness**. A saved 0% switches the backlight off. Use **Follow saved screen mode** only if you also want to recall a compatible screen. Both options default to off.
3. Launch a game, wait for two matching detection checks and inspect the screen. Close the game and check the desktop brightness. If necessary, use **Retry screen only**. The app can report command acceptance but cannot read back the physical picture.

Automatic display recall can use coolant or a verified reusable GIF slot where supported. Apply new animations manually. **Allow saved picture uploads on profile changes** is a separate opt-in for still pictures on matching displays. Existing repair approval is still required. Automatic profile changes leave fan control alone. A stop in OpenRGB also suppresses automatic reconnection for the session until you start or scan again.

## Review system health

Try **Quick view** in Profiles for a compact view of local readings. System health adds a read-only one-minute check and optional local history for workload comparisons. No new fan control is enabled.

Check **Overview** on the dashboard for the most urgent issues. Open **System health** for recommendations based on your cooling readings, GPU status, RAM lighting and drive health. Reading a recommendation does not change settings or start a test.

Compare the same workload and device over time. Missing or old readings limit what the app can recommend. Check the timestamp on cached SMART results, especially after a direct read is denied. Storage snapshot limits are separate from temperature history. Reducing retention deletes older entries.

The one-minute check observes readings. Fan calibration and static tests move fans. Review the selected groups, duty and duration. Keep the PC idle and attended. A GPU operation already in progress may need to finish before recovery. Stop on missing or stale readings, unexpected fan behaviour or rising temperatures. Verify recovery with the driver and fresh sensor evidence. Avoid load if in doubt. Acknowledging a warning does not verify factory control.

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

## If an update fails

- If GitHub is offline or packaging is still in progress, keep the working version and retry later. Do not override a digest error. Re-download from the official release.
- Keep a working ZIP and an independent settings backup. Save a stopped recording before restarting. A failed demo launch check triggers an attempt to restore the old files. The check cannot verify the native window or hardware.
- Close System Harbour and stop any GPU service. Confirm factory cooling and revoke permanent GPU authorisation before rollback, recovery or uninstall. Use **Settings → Updates → Restore a previous version** when available. A rollback keeps settings. A version that cannot read new targeting or startup rules may be blocked. Back up, then review the indicated options first.
- If an interrupted in-app update has left a recovery marker and the maintenance tool is intact, run `~/.local/bin/system-harbour-maintenance recover --factory-cooling-verified` only after those checks. If unavailable or refused, reinstall the same or a newer trusted ZIP and check settings before applying changes. Never delete a marker to bypass recovery.
- To remove the app after these checks, run `~/.local/bin/system-harbour-maintenance uninstall --factory-cooling-verified`. Configuration, backups and optional components remain. Revoke any unwanted permissions separately.

## Reporting problems

Record the build, expected action, observed behaviour, and whether a test ran in demo mode. Review the numbered profile report before sharing. Remove paths, hardware identifiers, account names and screenshots of private settings. Keep configuration backups private.
