# System Harbour beta privacy notice

The app uses a local loopback server. Configuration, saved graphics, game and application assignments, hardware readings, optional recordings, backups and rollback snapshots remain on your computer. There is no automatic report upload.

## Profiles and monitoring

The last 30 profile events stay in memory for the session. The copied profile report uses numbered profiles and includes local times, triggers, RGB and screen results and retry counts. It omits profile names, file paths, device identifiers and graphics. Review any report before sharing it.

Temperature and fan history is off by default. Choosing 7, 30 or 90 days stores daily averages in health-trends.json, grouped by workload and a hashed hardware identifier. Days use UTC. History excludes game titles, profile names and raw identifiers. **Clear and turn off** deletes this history for all devices. Storage health history and saved session reports have separate controls. Backups may include game assignments and images. Keep them private.

## Saved device choices and recovery

Device labels, targeting information and last choices can identify a particular setup. Recovery copies of damaged profiles can contain all original settings. GPU recovery reminders are stored locally per device. Clearing trend history leaves these records intact. Under storage health choose 10, 30 or 60 snapshot entries, or turn storage history off and delete the snapshots. Limit changes can permanently trim local records. Keep backups and crash reports private.

## Updates

Opening **Settings → Updates** reads local release notes. **Check for updates** requests the public GitHub release list for viperboothy/System-Harbour. If you enable startup checks, the app also makes this request on launch. **Download and verify** contacts GitHub and its asset servers for the selected ZIP. Requests expose the network address and updater user agent. They send no profiles, credentials, sensor readings or diagnostics.

The app holds the ZIP in memory and uses temporary files for validation. Installation saves a local rollback snapshot. Restoring a snapshot replaces application files and retains the current profiles. The optional dependency installer can download third-party software when authorised. Third-party applications have separate policies.

Uninstalling retains local configuration, backups, snapshots, optional dependencies and any system permission changes. Review these separately before deleting them.

Optional driver setup on supported SteamOS systems requests package metadata from PyPI and downloads the pinned files from its file servers. These requests disclose network information and package choices. Previous local driver environments are kept when a new one is selected. They are separate from app rollback snapshots.
