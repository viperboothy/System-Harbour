# System Harbour v2.0.0-beta.2

**Public testing beta.** The 39-file runtime keeps the existing layout. The following checks are still open before a release candidate or stable release. Automated checks use simulated devices.

* **Upgrade and recovery.** Offline fixtures cover older readers, the installer, backups, damaged settings, rollback and removal. Repeat the full regression suite with permitted local sockets and validate actual release assets, native restarts and installed launchers. Exercise the separate helper repair and removal procedures on an authorised test machine.
* **Hardware and safety.** Complete the [supervised checks](BETA_TESTING.md) and record observations per feature in the [compatibility matrix](COMPATIBILITY.md). Independently verify factory recovery. Keep unqualified header maps read-only, new curve rules and custom display designs in preview and automatic profile changes away from cooling.
* **Desktop and Gaming Mode.** Check setup, cancellation, keyboard, controller, screen reader, focus, contrast, scaling, multi-monitor changes and transitions with a native window. Measure the full process tree, USB activity, real games and a 24–72 hour soak. Fixtures and scripted UI checks cannot establish those results.
* **Distribution.** Resolve the project licence, [third-party terms and provenance](THIRD_PARTY.md), independent review of privileged components, repository access, credits, [privacy notice](PRIVACY.md) and [private reporting route](BUG_REPORT.md). Supply reviewed screenshots without personal data.
* **Publisher and approvals.** The 2.x updater requires a trusted public key and a detached signature. The beta.2 key has fingerprint `SHA256:tlfgJgF4xYWWYEkA7uC1HOTen4h+f9yT3pB9jP2Y/Ts` and trusts only this version. Verify custody, independent bootstrap, rotation and recovery using authorised artifacts. Later versions require their own key and release review. Reconcile all open failures, omissions and safety evidence before an RC. Stable publication requires a separate explicit owner decision.

## Historical records

# System Harbour v1.9.0-beta.44 · prerelease

Beta.44 passed 1,012 automated tests on each of two Python installations. The new USB driver setup is separate from the app update. A clean CPython 3.14 test verified the installed driver and its dependency metadata on SteamOS. Real-device response still needs observation.

Beta.40 passed 934 automated checks, beta.41 passed 960 and beta.42 passed 977. Follow-up testing covers interrupted lighting restoration, older rollback formats and cooling consent. See the repository development checklist for stage evidence.

Before updating, save a recording, back up profiles, end tests and verify factory cooling. The privileged GPU helper has changed since beta.39. Permanent GPU authorisation requires a separate repair if retained. Stop if the driver or sensors cannot establish a safe state. See BETA_TESTING.md for hardware checks.

GitHub digests, archive checks and demo launch probes do not provide independent publisher signatures. Review signing custody, distribution terms, dependencies and native hardware evidence before a release candidate. No stable release has been approved.

## Earlier records

# System Harbour v1.9.0-beta.39 — pre-RC readiness

## Beta.39 verification

901 automated tests passed, including simulated game and desktop switches, retries, device changes, profile exclusions, backup import, stale readings, recovery, update filtering and rollback. Isolated browser checks covered keyboard selection, opt-in persistence, workload history deletion, update confirmation and snapshot selection. The beta.38 updater accepted the new package layout in an isolated install. See [the checklist](BETA_TESTING.md) for remaining native tests.

## GitHub updates

Choose **Settings → Updates → Check for updates**. Read the release notes, then choose **Download and verify**. After stopping tests, closing the GPU administrator session and verifying factory cooling, confirm and select **Install and restart**. The updater checks published SteamOS packages, including beta releases. It ignores repository commits, draft releases and older versions. Use the ZIP installer on versions before beta.38. Startup checks are optional from beta.39. The stable channel excludes prereleases. No separate GitHub account or administrator prompt is needed for the application update itself.

The current installer checks a fixed set of application files and the version in three locations. A release with a changed file layout requires a manual installation. When GitHub is offline, keep the current version and check again later. A file replacement error triggers an attempt to restore the previous files. For an interrupted installation or a failure to launch, retain a known-good ZIP for recovery. The updater leaves dependencies and privileged helpers alone. Review Authorisation if an updated GPU helper is required.

## Recovery from beta.39

Choose **Settings → Updates → Restore a previous version → Find local snapshots**. Check the date, version and warning. Revoking permanent GPU authorisation is required for rollback. A compatible snapshot from beta.38 onwards can restore application files. Back up settings separately. Use a known-good installer if the app will not open.

An install or rollback initiated by beta.39 checks the replaced files by starting the demo backend in a temporary home. A failed check triggers an attempt to restore the previous files. The check cannot establish native window, USB or power-loss recovery. Beta.38 uses its existing installation code when upgrading to beta.39.

The displayed SHA-256 checksum comes from GitHub. No signing keys ship with the app. Independent publisher signatures, key custody and key rotation remain open for a stable release.

## Local maintenance

If you enabled persistent RAM access and want to revoke it, open **Settings → Lighting → Automatic RGB setup → Remove RAM access** before rollback or uninstall. Restart the computer afterwards. The app's rollback and uninstall commands leave the system udev rule in place.

Stop all active tests, verify factory cooling, and exit the application including its tray. Use Settings → General to back up profiles. Install the new release normally. Upgrades snapshot the previous managed application files in the existing config directory; these are local integrity-checked copies, not signed packages. Keep original release ZIPs. A missing or damaged old installation can cause snapshot preflight to refuse; preserve existing config and reinstall from a known-good archive after manually reviewing the old application directory.

- `system-harbour-maintenance list` — list snapshots.
- `system-harbour-maintenance rollback SNAPSHOT_NAME --factory-cooling-verified` — restore selected application files; current files are snapshotted first. Existing profiles are not migrated backwards; restore an appropriate backup if needed. The launcher and maintenance utility remain current. Optional dependencies are not rolled back.
- `system-harbour-maintenance uninstall --factory-cooling-verified` — remove managed application files, launcher, desktop and owned autostart entries. Retains configuration, snapshots, optional dependencies and maintenance utility. Does not remove driver/OS changes or stop root services. Revert those explicitly in the existing recovery tools first. Reinstall from the desired ZIP to recover.

## RC.1 acceptance gate (not passed by automated tests)
1. Main AM5 and portable AM4 systems: verify install, setup, detection, absent panels, RGB, LCD, notifications, backups and rollback. Use factory cooling for games.
2. Sleep/resume and idle USB recovery: confirm readings become fresh, absent hardware stays unavailable and no unqualified or login-time experimental cooling starts. Never unplug essential cooling while powered.
3. Check native desktop and Gaming Mode transitions, tray notifications, reboot behaviour and startup configuration. Gaming Mode integration is not implemented/validated.
4. Measure whole application process-tree CPU/RAM at idle, startup, minimised and gaming. Historical demo benchmark results cover only the Python backend.
5. Validate each device/firmware/driver combination. Keep existing experimental idle-only, supervised, time-limited cooling restrictions. Do not enable unattended cooling based on mock or gaming data alone.
6. Test keyboard navigation, focus, contrast, scaling, screen readers and native layout; conduct independent security and dependency provenance review.
7. Select licence, approve privacy notice, publish credits, review repository access and establish a signed release process. The optional updater checks the GitHub asset SHA-256 digest. It does not independently authenticate a publisher signature.
8. Run full regression suite and record results. RC.1 may be tagged only when owner accepts the remaining physical and distribution gates.

## Historical beta.25 automated evidence
- 717 unittest cases passed (Python and Node fixture checks).
- Isolated beta.18 install → beta.25 upgrade → snapshot rollback → uninstall completed successfully.
- JavaScript syntax and installer shell syntax passed.
- Demo benchmark: startup 1073.41 ms, 30 live requests median 1.411 ms / p95 2.201 ms, backend CPU 0.8% of one logical CPU and RSS 98.5 MiB. Single run on the build host; not physical SteamOS or end-to-end renderer performance.

## Beta.31 verification
- 762 automated unittest cases passed; JavaScript syntax and isolated beta.30 → beta.31 upgrade verified. Privileged GPU helper is byte-identical.
- Startup sequencing, initial profile selection, automatic switching precedence, saved preference autosave and demo HTTP startup covered by regression tests. Native SteamOS startup and physical LEDs remain to be validated; GPU privileges and automatic cooling safeguards unchanged.

## Beta.30 verification
- 754 automated unittest cases passed; JavaScript syntax passed; isolated beta.29 → beta.30 install upgrade verified. Privileged GPU helper is byte-identical to beta.29.
- Profile dashboard synchronization and user-originated dropdown autosave regressions added. Simulated accepted-command snapshots distinguish successful versus skipped/failed RGB and LCD commands; real hardware still requires supervised validation. No change to privileged GPU helper or unattended cooling limits.

## Beta.29 verification
- 747 automated unit tests passed; JavaScript syntax, shell syntax, and the authorisation button-state fixture passed. Isolated beta.28 → beta.29 upgrade verified.
- The one-time native graphical administrator prompt and actual systemd installation are not tested on the build host (no graphical polkit agent). Validate install, repair, revoke, cancellation, reboot, and physical cooling on SteamOS before RC.1.

## Beta.28 verification
- 737 automated unittest cases passed; JavaScript and shell syntax passed; systemd-analyze verify accepted the socket and service definitions. Isolated beta.27 install → beta.28 upgrade completed and included the new script. No root service was activated on the build host.
- Permanent GPU authorisation is optional; root-owned service, restricted UID socket, operation allowlist, unchanged idle-only supervision. Revoke before rollback/uninstall. Native systemd activation, SteamOS persistence and physical GPU cooling remain to be verified. Independent security review is still required before RC.1.

- Beta.26: profile autosave and automatic cooling selection added. Real automatic fan application remains a release blocker pending validated unattended control.
