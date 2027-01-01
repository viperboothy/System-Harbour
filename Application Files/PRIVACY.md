# System Harbour privacy notice

System Harbour runs a local loopback server. The browser or desktop window uses a private session link. Keep this link and any terminal output containing it private. The app does not require an account or automatically upload reports.

## Profiles and process detection

The app stores your hardware selections, saved graphics, lighting choices, profile rules, Steam IDs and application paths locally. Names and graphics may identify you. If you enable switching, the detector can read processes owned by your account. It checks the SteamAppId field of process environments and executable paths, including command-line information for supported Windows applications. It does not retain the rest of the process environment. Launcher exclusions change matching. Foreground-only detection uses X11 window information where available. A Gamescope session hint comes from local environment variables.

The last 30 profile events stay in memory for the session. The copied event report uses numbered profiles, local times, triggers, lighting and screen results and retry counts. Review it before sharing. Other screens may show full names and paths.

## Readings, history and deletion

Live monitoring can display hardware models, readings and running activity. You control saving and sharing. Demo records use separate names. A comparison code, time series or unusual hardware combination can still identify a setup or reveal a pattern of play.

| Record | Contents | Retention and deletion |
| --- | --- | --- |
| Minute history | UTC minute averages, workloads and local codes for device and game comparisons in `sensor-timeline*.json` | Off by default. Choose one or seven days. **Delete and turn off** clears all devices in the current mode. A new opt-in uses new codes. |
| Daily history | UTC daily averages, workload and a hashed hardware reference in `health-trends.json` | Off by default. Choose 7, 30 or 90 days. **Clear and turn off** deletes the daily records. |
| Storage health | Separate snapshots with drive health evidence | Choose 10, 30 or 60 entries, or turn storage history off and delete the snapshots. |
| Saved monitoring and exports | Session reports and exported files, including CSV sample times, values, workload and numbered sessions | Keep and delete these files yourself. History deletion leaves copies you saved, shared or copied to the clipboard. |

Minute and daily history omit game titles, profile names, raw device identifiers and file paths. Shortening retention can permanently remove records. Pruning runs while the app uses the history. Closing the app pauses pruning.

If a history setting changes in another window, refresh before saving again. An error during deletion pauses recording in the affected window. It may leave earlier files or preferences in place. Check storage, refresh the history and retry deletion. Confirm saving is off before assuming that collection stopped everywhere.

## Diagnostics, backups and recovery

**Generate limited diagnostic report** selects local OS, kernel, processor, memory, board, GPU, cooler and storage model details, driver and dependency status and discovery flags. It omits raw logs, saved profiles, paths and dedicated serial fields. It filters common identifiers in device labels, but free text can still contain private details. Review the displayed report. Saving writes a private local JSON file. The separate full system inventory contains more detail. Copy uses whatever is displayed.

Settings backups can contain profiles, images, assignments and saved layouts. Import validation turns off automatic switching and screen recall and strips sensitive approvals. Private `settings-before-*` directories can include the original settings, startup and login choices, including data excluded from an import. Treat these copies and damaged-profile recovery files as confidential. GPU recovery reminders are separate records. Keep them until factory control has been independently verified.

## Optional network requests

- Opening Settings → Updates reads local release notes. **Check for updates** asks GitHub for public releases of viperboothy/System-Harbour. An optional startup check makes this request on launch. Downloads contact GitHub and its asset servers for the selected ZIP and, for the 2.x channel, a detached signature. Verification uses local tools. The installed public key is limited to version 2.0.0-beta.1.
- Optional driver, SDK and Qt setup may contact PyPI and its file servers. Automatic OpenRGB download uses Codeberg. A separate USB permissions action can request the pinned upstream rule from GitHub. Each requires an explicit setup action.
- These requests disclose network information, request details such as the user agent and the chosen package or release. The app does not attach profiles, credentials, readings or diagnostics. Third-party software and redirected downloads have their own policies.

## After an update or removal

The updater validates a ZIP using memory and temporary files and keeps local rollback snapshots. Restoring an app snapshot retains your current settings. The optional driver selector keeps previous environments separately. A failed setup can retain a private incomplete copy.

Removal deletes the recognised launchers and the app-managed login entry. It stops if another configuration owns that entry. Settings, exports, backups, snapshots, the maintenance command, optional dependencies and system permissions remain. Review personal login entries, Bash aliases and backups separately. Use the separate permission controls before retiring a system. See [reporting a problem](BUG_REPORT.md) for safe sharing.
