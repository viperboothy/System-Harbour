## v2.0.0-beta.2 · Dashboard and controls for SteamOS

In Profiles, applying a saved cooling profile now opens a visible progress window even when Cooling is hidden. Use Stop remaining steps during the operation or Close after it finishes. Escape dismisses a finished result. Completed steps may still be active. Cooling confirmation and device checks are unchanged.

Try the new layout in demo mode first. Device support, long runs and physical recovery still need independent verification.

- Use the sidebar to go straight to Dashboard, Monitoring, Cooling, Lighting, LCD Display, Profiles, System health or Settings. **Compact sidebar** leaves more width for the current page. The top bar keeps Quick view and Notifications within reach.
- Dashboard starts with four readings, the active profile and three shortcuts. Open **Details** for history, other readings and the dashboard layout. The health link opens diagnostics.
- **Cooling** separates Overview, Device controls and Curve designer. **Lighting** separates Colour & effects, By device and System sync. **LCD Display** separates Screen controls and Layout designer. **Profiles** keeps saved profiles and Automatic switching together. Switching pages leaves drafts in place. Check the target and the effect before applying a change.
- On a new installation, review setup before enabling automatic device startup. Skip optional downloads, permissions and hardware checks to continue offline. Existing installations keep their choices. Check the summary before saving.
- Arrange dashboard widgets, select compact or expanded view and adjust the refresh interval. A missing or stale reading means the current value is unknown. Check the warning and the active controller before relying on a displayed speed.
- Preview cooling curves with numeric entries, arrow keys or dragging. Editing points and grouping targets leave fans alone. Motherboard header mapping stays read-only. Use only the separate supervised tests for eligible controls.
- In Lighting, save groups, palettes, favourite presets and per-device choices. Check the target and the difference between Off, zero brightness and Leave unchanged. Blackout has a separate restore action. A partial result needs review.
- In LCD Display, preview a layout and associate it with a profile. Preview designs stay on the desktop. Device commands still require a compatible Kraken and separate choices for brightness, mode and still uploads. Check the physical screen after an accepted command.
- Review which assignment won, pause with a manual hold or use Quick view to inspect profiles, lighting, readings and warnings. Example profiles leave automatic cooling off. Gaming Mode detection is a session hint. Real controller and transition tests remain open.
- Health can retain minute averages for one or seven days and daily averages for longer comparisons. Each is optional. Review exports privately. Storage snapshots have a separate limit and deletion control.
- Back up before upgrading. A restored profile may require new consent. Rollback can be refused when an older writer would lose settings or resume automation. Keep your previous installer and backups. This beta requires the signed SteamOS archive. Its public key is valid only for v2.0.0-beta.2. Check the signature with an independently authenticated key before opening the installer.

### Safety guidance for this checkout

The entries below describe earlier versions. Experimental cooling is limited to approved, timed, supervised idle tests. The current GPU watchdog checks a 20% utilisation ceiling when load is reported. Startup needs an actual idle reading. Keep factory cooling for games. Stop if readings expire, equipment disappears, temperature rises unexpectedly or control is uncertain. Verify factory recovery independently before continuing. A speed reading, command acknowledgement or cleared reminder alone cannot establish recovery.


## v1.9.0-beta.44 · Verified SteamOS dependency setup

Includes the beta.43 lighting, profiles and cooling changes. Optional liquidctl setup now checks the real SMBus interface and uses a separate environment on supported SteamOS Python 3.14 systems. No existing dependencies are replaced by the application update. Users of permanent GPU authorisation upgrading from beta.39 still need to review Repair / update before GPU control.

## v1.9.0-beta.43 · Independent lighting, safer tests and profile recovery

Includes beta.40 through beta.42. Back up profiles before updating. End all active tests and verify factory cooling. The GPU helper has changed since beta.39. If you use permanent GPU authorisation, review Settings → Authorisation → Repair / update before using GPU control. See Settings → Hardware for timed tests and Settings → Profiles for independent startup and screen options. Verify physical responses yourself. GPU control remains experimental and supervised.

## v1.9.0-beta.42 · Cooling recovery and monitoring

Review physical fan tests and the changes to be made before the countdown. Readings expire when the application loses contact. Storage health shows the freshness of cached data and any denied direct read. An existing permanent GPU authorisation requires a separate repair after this update. Stop all tests and verify factory cooling first, then open Settings → Authorisation and review Repair / update. No privileged changes are made by the updater.

## v1.9.0-beta.41 · Profiles and Hardware Test Centre

Open Settings → Hardware for short, user-initiated lighting and LCD checks. They offer a countdown and attempt to restore the last accepted command. Verify the result by eye. Check profile assignments before renaming a profile. Use Quick view to review a selection without applying it.

## v1.9.0-beta.40 · Lighting and recovery

Protect damaged profiles and separate saved profiles from live commands. Check the selected lighting target before applying a preview. Review GPU recovery status before relying on a historic reading. Save or explicitly discard a stopped monitoring session before an update or rollback. Automatic OpenRGB downloads and the optional USB rules now have pinned integrity checks. No change to automatic cooling permissions.

## v1.9.0-beta.39 — Kraken screen switching and update recovery

- For a dark desktop and a lit screen in games, enable **Settings → Profiles → Follow profile brightness**. Keep automatic profile switching on. A saved 0% turns off the backlight. Leave **Follow saved screen mode** off if only brightness should change.
- Both options start off. Screen commands check the saved Kraken and retry transient failures twice. The dashboard reports command acceptance. Check the physical screen to confirm the result. Retry the screen alone in Profiles.
- The profile editor separates lighting, brightness, screen mode and cooling. Automatic screen switching never uploads pictures or changes cooling. A previously verified GIF can be reused on supported hardware. New graphics require manual application.
- Open **Quick view** for readings and profile selection. **System health** compares workloads and offers a read-only one-minute check. Optional local trend history can be cleared and disabled.
- **Settings → Updates** adds optional startup checks, stable or beta selection, a visible SHA-256 checksum and recovery from compatible local snapshots. Installation still needs confirmation. Keep a working ZIP for recovery.

## v1.9.0-beta.38 — hardware recommendations and in-app updates

- Use **Settings → Updates** to check public GitHub releases, read the notes and download a newer SteamOS build. The app checks the GitHub SHA-256 digest, ZIP contents, Python syntax and version before offering **Install and restart**. The previous installation is saved for rollback. Your profiles and preferences stay in place.
- Finish tests, verify factory cooling and close the GPU administrator session before restarting. The update restart skips automatic GPU testing. Future updates require a published GitHub release with a compatible SteamOS ZIP. A new file layout may require the manual installer.

- **Overview** and **System health** prioritise urgent readings and suggest what to check next. Paused cooling readings, incomplete RAM lighting detection and limited SMART access have separate guidance.
- **GPU fan control** distinguishes an idle controller from a supervised profile that has stopped. A stop or reset still requires checking factory cooling before putting the GPU under load.
- When AMD fan controls are missing, the app compares the saved driver setting with the running driver and the last startup time. If the setting was saved after startup, it recommends a restart. If the setting is still disabled after a restart, it directs you to diagnostics.
- Viewing recommendations leaves fan settings, driver options and permissions unchanged. Physical fan response still needs checking on the target hardware.

## v1.9.0-beta.37 — repair missing RAM lighting

- If OpenRGB sees the graphics card but the RAM has disappeared, open **Settings → Lighting → Automatic RGB setup**. Choose **Repair RAM RGB** or use **Set up RGB automatically**. For a supported kit, the app checks the motherboard connection and offers an access repair when needed. Save your work before approving a live scan. The repair leaves saved lighting settings, including **Off**, unchanged.
- If both modules already work, **Keep RAM access after restart** offers the persistent permission without another live scan. The desktop administrator prompt authorises a udev rule for one motherboard SMBus adapter. Other apps in the active local session can also access all devices on that bus. The rule leaves other adapters and group membership unchanged.
- Use **Remove RAM access** and restart the computer before rolling back or uninstalling if you want to remove the rule. Native SteamOS permission handling and physical LED response still need testing.
- The app checks for one usable OpenRGB controller per module on the matched kit. An incomplete scan reports the missing RAM even if GPU lighting works. Two GPU authorisation tests now isolate temporary prompts from the host's installed service. The cooling code is unchanged.

## v1.9.0-beta.36 — smaller release package
- The release ZIP omits the standalone backend benchmark and Python regression tests. Upgrading removes the previously installed benchmark after saving the rollback snapshot.

## v1.9.0-beta.35 — LACT authorisation and qualified startup
- A saved **Allow automatic LACT service stop** approval is now honoured by the qualified automatic GPU startup path as well as existing manual GPU Apply/Start controls. Only the existing LACT daemon service may be stopped; the helper rechecks conflicts before writing. If other software or an unmanaged LACT process is present, the operation is skipped or refused. Closing the LACT application window may still be necessary. No uninstall, permanent service disablement or startup setting changes.
- System Health, Overview and Authorisation distinguish permission from an actual stopped service. Approving alone never stops equipment-control software. When only the approved LACT service is detected, System Health links to Cooling rather than asking for permission again. A conflict stays visible until live detection confirms it has cleared.
- Automatic takeover requires the saved LACT approval, remembered authorisation, a previously qualified startup curve, the ready permanent GPU helper, idle telemetry and existing safety checks. A service start request does not mean the fan response or stopped conflict is verified. No change to the installed root helper; no authorisation repair required. Physical SteamOS testing remains pending.

## v1.9.0-beta.34 — optional GPU safety advisories
- Settings → Cooling → Cooling watchdog adds **Enable automatic GPU safety advisories**, enabled by default. Disable it to pause optional automatic GPU temperature and competing-controller health checks in Overview notifications, notification history and Qt tray alerts. Pending GPU advisory alerts are discarded immediately; earlier history remains. Other device health checks and background cooling service failure notices remain active. An explicit System Health view and user-started recordings still show GPU observations; live telemetry remains available for the dashboard and temperature lighting.
- The option is a local, automatically saved preference, not a profile setting or a permission. Restoring a configuration backup resets it to the enabled default. Simulation remains preview-only and can demonstrate warnings independently. No cooling operation is triggered by changing this option.
- The independent mandatory GPU watchdog, firmware safeguards, conflict detection before control commands, experimental idle-only limits, two-hour background service limit, startup qualification and factory recovery are unchanged. Custom unattended cooling and gaming-load qualification are not established. No permanent authorisation reinstall is required.
 
## v1.9.0-beta.33 — qualified GPU cooling on manual app launch
- Settings → General → Startup profile now offers **Enable verified GPU auto-start** and Disable GPU auto-start. The preference is off by default. Select and enable a saved startup profile that includes GPU cooling. Use an editable, temperature-dependent AMD curve with Zero RPM off, install permanent GPU authorisation, and remember GPU, background and administrator approvals. Fully relaunch with the profile selected, then manually start Background GPU cooling in Settings → Cooling → Advanced options. Wait for the background watchdog's verified matching response, physically check the fans, and explicitly enable the option in General. The running curve must exactly match the startup profile; a matching individual GPU draft takes priority over the master preset as in the editor.
- Next visible, manually opened app launch: after startup profile selection, recheck exact profile/curve, PCI identity, kernel, driver ranges, installed permanent service, approvals, fresh idle fan/thermal/load telemetry and lack of competing controllers. Start the existing background service once without an authentication fallback. Existing active services are left alone; unknown/failure statuses, hidden/login/headless launches, changed settings, missing telemetry, high load and conflicts skip the attempt with a notification. Nothing retries during the same launch. Stop cooling manually before installing or gaming.
- The existing root worker independently validates and checks the live fan response, supervises cooling, and requests factory recovery on stop or detected safety failure. The background test may continue when closing the application and is limited to two hours; supervise it at idle. Starting the service is not a successful fan-response verification. This is not automatic gaming cooling, boot-time cooling, or an unattended qualification. The exact GPU/kernel/profile must be requalified if modified. Disabling the preference does not stop a running service; use Stop background GPU cooling. Profiles and backups never grant auto-start approval; restore clears it.
- The root helper and permanent authorisation installation are unchanged. Physical SteamOS hardware validation is still required; automated tests exercise the qualification/skip conditions using mocks.
 
## v1.9.0-beta.32 — GPU startup dashboard restoration
- Startup and automatic profile switches populate the individual GPU fan editor, not just the System-wide cooling panel. A validated saved individual GPU draft takes priority for the editor if its PCI address and model match; otherwise an included GPU group uses the selected master preset and minimum to build a valid curve for the detected driver. The master and individual editor remain separate; explicit Apply profile uses the master cooling plan.
- If GPU detection is delayed, the profile's GPU editor restore remains pending until a supported device is available. A newer profile selection or intentional GPU edit cancels stale pending settings. Incompatible saved curves are not copied across GPU models, and invalid master curves are reported. Saved per-profile data is preserved.
- Preset, curve graph, minimum duty, Zero RPM preference and GPU heading are updated as editable settings only. Live RPM and active cooling status remain separate. Startup does not start background cooling or issue fan writes; use existing explicitly authorised supervised Apply/Start controls for physical tests. No change to the permanent GPU authorisation helper.

## v1.9.0-beta.31 — startup profile reliability
- Settings → General → Startup: choosing a saved startup profile enables and immediately saves that preference. The checkbox can disable it, and the Save button remains available. Status shows the preference for the next launch and the last startup result.
- The backend resolves the chosen startup profile once, after hardware and approved OpenRGB startup checks finish. An early status request does not consume the startup attempt. Reopening or polling the UI does not reapply lighting.
- Startup selects the configured profile on the dashboard even when automatic game switching is disabled or the lighting command fails. Startup applies only supported RGB commands; cooling values are selected for review, no fan commands or Kraken display writes. A missing/deleted startup profile is reported without applying a fallback.
- With automatic switching enabled, the chosen startup profile remains selected initially. An assigned game/application or schedule can take over after detection. When that trigger ends, the configured default desktop profile applies normally. With startup disabled, the existing desktop automation behaviour is unchanged.
- Permanent GPU authorisation and cooling safeguards are unchanged. Native SteamOS startup and physical LED response still require testing.

## v1.9.0-beta.30 — profile dashboard synchronisation
- Applying profiles now hydrates the master dashboard from the returned saved profile, refreshes preset headings and keeps the saved group selections and duty sliders, even if particular hardware is unavailable. The profile master floor takes precedence over stale individual GPU drafts; late hardware discovery restores the selected profile floor.
- A lightweight accepted-command RGB snapshot updates the individual NZXT and OpenRGB controls and only updates Kraken brightness after an accepted brightness command. Failed and skipped targets are not represented as successfully changed. Off profiles display 0% master brightness. Physical output remains unverified.
- User-operated custom dropdowns now save dashboard changes to the selected profile, without saving programmatic profile restoration back over the profile. Radiator and case preset changes also save their derived individual values.
- Manual and automatic profile dashboard updates use the same master selection path; automatic fan writes remain disabled and automatic switching does not apply Kraken display changes. Existing authorisation service and hardware safety limits are unchanged.

## v1.9.0-beta.29 — in-app permanent GPU authorisation
- Settings → Authorisation → Permanent GPU authorisation now includes Install authorisation, Repair / update and Revoke authorisation. Verify factory GPU cooling and stop all GPU tests first. Click the appropriate button, confirm, and approve the native Linux administrator prompt. No terminal or app restart is needed when the graphical authentication agent is available.
- The app requests only one fixed setup operation via the desktop authentication agent. It snapshots the bundled installer and GPU helper before approval, does not collect passwords, and temporarily locks GPU operations during setup. It validates the final service state; cancellations or failures are displayed without automatic retries.
- Manual Konsole recovery remains available (see below). Repair after updating from beta.28 if the installed helper hash no longer matches. Hardware support, GPU-only service permission, idle-only watchdog, and factory recovery limits are unchanged; no cooling starts automatically.
- Native SteamOS graphical administrator prompt and live service installation still require testing.

## v1.9.0-beta.28 — optional permanent GPU authorisation

After installing this update normally, open Settings → Authorisation → Permanent GPU authorisation. Stop all supervised cooling (including background GPU cooling), verify factory cooling, and exit the application including the tray. In Konsole, run:

```bash
sudo /bin/bash "$HOME/.local/share/nzxt-rgb-controller/permanent-gpu-auth.sh" install
```

One administrator-authorised installation enables a local systemd socket for the installing Linux UID. Its root-owned helper runs only fixed, validated GPU operations; it does not run arbitrary commands, store your password, change sudoers, or start fan control on boot. Other software running as the same account can request the supported operations. Supervision, hardware checks, conflict checks, recovery and idle-only two-hour background limits remain. Remembered/supervised approvals still apply in the UI. SMART, driver setup and other privileged actions are separate. No unattended gaming-load validation.

To revoke, close the app and verify factory cooling again, then run the same command with `revoke` instead of `install`. Revoke before uninstalling or rolling back; after an app update, reinstall the privileged helper if the status says update required. SteamOS updates may remove the service; check status after updates. If setup fails due to a read-only or untrusted destination, leave OS protection enabled and use ordinary temporary approval instead. This is a development beta, not an audited security boundary or verified physical-hardware build.

## v1.9.0-beta.27 — reusable GPU approval

- Settings → Authorisation: tick Remember administrator approval, then Unlock GPU cooling opens the existing private GPU helper once, explicitly, without changing fans. The extended session expires after two hours without requests or on application exit; ordinary remembered approval retains its 15-minute timeout. Untick remembered approval to lock. No passwords or new OS permissions are stored. SMART and driver setup are separate privileged operations. The cooling watchdog and background service limits are unchanged.

## v1.9.0-beta.26 — profile selection and dashboard autosave

- Dashboard system-wide RGB and cooling edits save automatically to the named profile selected at the time of the edit. Each edit merges only its changed fields. Save status is displayed on the dashboard; saving does not apply fan commands.
- Explicit profile selection loads saved master controls and available individual control drafts. Individual device drafts are not automatically replayed as hardware commands. Applied compatible Kraken display modes and brightness can be captured; saved image data remains private to the backend.
- Game/application/schedule switching selects the saved cooling preset alongside RGB, even when RGB is disabled or a lighting command reports failure. It reports cooling separately. Real automatic fan writes remain gated: GPU background cooling is still an idle-only supervised test, and unattended radiator/case switching is not yet physically validated. Demo selection is simulated only. Use verified factory GPU cooling for gaming.
- Changing a profile does not grant privileges, start an experimental cooling session, or restart the automatic detector. Unavailable devices retain saved settings. Existing profiles and backups remain compatible.
- Before RC.1, validate each cooling method on actual hardware, including sustained loads, transitions, thermal response, competing software, and recovery. This release does not establish those results.

## v1.9.0-beta.25 — combined pre-RC readiness update

- Read-only live telemetry expires after a bounded interval; Linux suspend time is included. Monitoring retries without automatically reapplying cooling. Thermal lighting session is stopped on application exit.
- Local HTTP requests now reject duplicate Host/token/Origin and ambiguous request framing, non-finite JSON and oversized requests. Body reads have an inactivity timeout. This is targeted hardening, not an independent security audit.
- Installer snapshots previous managed application files; new `system-harbour-maintenance` command lists, restores or removes local application files with explicit cooling verification and an instance lock. Profiles, snapshots, optional dependencies and OS changes are retained. Rollback checks file integrity and syntax, not authenticity.
- Settings → General → Help and maintenance: feature support, recovery, Gaming Mode, permissions, backup/rollback and privacy guidance. Additional no-device and failed-discovery simulation presets, keyboard focus and reduced-motion styles.
- Bundled compatibility matrix, privacy draft, third-party credits, bug template, RC acceptance checklist and isolated demo benchmark. No new hardware writes, no remote updater, no extension of experimental cooling leases. Native physical, accessibility, dependency/licence and independent security validation remain outstanding. Not RC.1.

## v1.9.0-beta.18 — release preparation and reliability

- Settings → General → Monitoring preferences: live Python backend CPU (one logical CPU = 100%) and resident memory. No extra hardware sensor polling; values exclude Qt, OpenRGB, subprocesses and independent cooling services. Nonessential profile and heading refresh work is reduced when the document is hidden. Startup and GPU/USB performance still need physical benchmarks.
- Settings → General → Desktop: opt-in native Qt tray health warnings. Two consecutive observations are required; a continuously active warning is notified once, reappearing alerts have a five-minute cooldown, and simultaneous warnings are grouped. The overview retains four-per-page pagination. No demo or simulator alerts; OS/tray availability and browser throttling may affect delivery. This is not a safety watchdog.
- Read-only GPU/host polling failure and recovery are recorded in notification history. The existing polling retry, OpenRGB verified reconnect, hardware detection and watchdog paths remain; no automatic cooler reinitialisation or new control commands.
- Backup and restore: list up to 50 previously saved local backups and stage selected backups without the browser's 6 MiB import limit (validated local limit 70 MiB). Demo files are separate. Restore backs up prior data and disables automatic switching/startup lighting, and does not import saved approval selections. No full OS or standalone LCD backup; preserve original packages and review profiles before applying.
- System inventory: generate, preview, copy or save a limited diagnostic JSON locally, containing hardware model and software versions, discovery outcomes and dependency availability; excludes raw logs, profile names, paths and explicit serial fields. Review before sharing; no automatic upload.
- Installer validates bundled file presence and Python syntax before copying. On hosts with flock it refuses to update while the real controller holds its instance lock. Use a known-good archive to repair or roll back application files; profile compatibility with older releases is not guaranteed. No online updater or automatic rollback.
- No changes to hardware command policies, idle-only cooling gates, driver limits or firmware protections. Support for additional hardware and native Qt/SteamOS testing remains unverified.

## 1.9.0-beta.17 — notification pagination and recording title

Overview displays four active notifications per page, with previous/next controls only when needed. Page selection survives live polling and clamps when alerts clear. Gaming test recording uses the neutral placeholder “Test title”. No hardware control changes.

## 1.9.0-beta.16 — simplified overview notifications

Overview displays all active notifications without navigation or history buttons. History remains in System Health. No hardware control changes.

## 1.9.0-beta.15 — hardware-adaptive overview and simulation

- Confirmed absent NZXT panels are hidden even if optional automatic hiding is disabled; the Kraken LCD overview requires a selected usable compatible device. Unknown hardware still has recovery/diagnostics.
- Overview notifications reuse current System Health observations; attention comes before unverified readings. No hardware action is triggered by alerts.
- Settings → Hardware simulation provides isolated fictional AMD/NVIDIA/Intel, cooler, RGB, fan, temperature, storage, permissions and service scenarios with dashboard and health previews. It is not a live dashboard emulation or physical validation. Existing `--demo` remains a separate mock application.
- Test no NZXT hardware, failed discovery, selected compatible Kraken, settings reopen, notification updates, simulated faults and unchanged real preferences. Native SteamOS testing remains required.

# System Harbour — v1.9.0-beta.15 local beta candidate


## v1.9.0-beta.14 — Setup authorisation and health guidance
- Optional GPU approval selections in the setup wizard; explains other feature permissions. No automatic hardware writes, privilege grants or background service start.
- Health observations include remediation and navigation; LACT process/service are grouped and background cooling status is distinguished from factory cooling.
- GPU health advisory warning/high thresholds: core 80/90°C, hotspot and memory 90/100°C, reduced when lower driver limits are reported. Driver values and cooling safeguards are unchanged.

## v1.9.0-beta.13 — Interface consolidation
- Consistent dashboard, Settings, monitoring and health layouts; compact profile shortcuts and general preferences grouped by everyday use. Correct stale About and release version labels.
- Temperature effect controls first, saved rules in a disclosure, and a stop control visible on all main pages while active. Existing commands, configuration keys and safety limits unchanged.
- Native SteamOS and physical device verification remain required.

## v1.9.0-beta.12 — Settings navigation repair
- Remove the obsolete temperature-editor reset from the Settings opening handler. Inline RGB temperature controls remain in place when opening or closing Settings. No hardware commands or safety changes.

## v1.9.0-beta.11 — Integrated RGB temperature effects
- Temperature effect is offered in the standard system-wide, NZXT and OpenRGB effect selectors only when compatible targets are detected. One shared editor appears inline; individual effects scope writes to the chosen device/channel, system-wide effects retain target checkboxes. Saved profile rules are preserved; explicit supervised start, fresh readings and the 15-minute limit remain unchanged. No cooling or LCD changes.

## v1.9.0-beta.10 — Dashboard lighting, LCD preview and storage history
- Open the shared temperature effect editor directly from Individual lighting, or load saved rules for the selected profile. Explicit supervised start remains mandatory; no unattended activation, cooling or LCD writes.
- LCD designer: custom two-sensor layout, font, background and text size; optional live on-screen preview from existing telemetry. Hardware uploads remain static and manual.
- Silent startup storage snapshot: ordinary NVMe SMART and UDisks2 cached health when available, no password prompt or permission modifications. Cache age is labelled; stale or missing results do not establish a pass. No automatic SATA SMART command. Explicit manual authorisation remains available for full checks if OS access is restricted. Local snapshot history (60 recent checks, separate demo history), temperature observations and mounted local filesystem capacity. Clear history explicitly; no periodic SMART polling.
- Native SteamOS and physical lighting/LCD validation remain outstanding; the 15-minute lighting restriction is unchanged.

## v1.9.0-beta.5 — Temperature lighting layout fix
- Responsive per-target cards separate device names, sensor selection, brightness and colour stops. Dynamic sensor and transition selectors use the existing dark application-rendered dropdown instead of the native Qt popup. Disconnected selector instances are cleaned up by the existing UI refresh loop. No hardware commands or safety settings changed. Native SteamOS verification remains outstanding.

## v1.9.0-beta.4 — Custom temperature lighting and saved rules
- Settings → Lighting: independent per-device colour stops (2–8, strictly increasing 0–125°C), stepped or blended colours, and sensor defaults. Blending changes the calculated colour, not the 30-second hardware update interval.
- Save and load rules in any existing hardware profile. Missing devices remain saved and are shown as unavailable; no fallback writes. Standard profile edits preserve saved rules; explicit empty-rule save clears them. Backups include rule data but never authorise hardware.
- Starting temperature lighting still requires fresh telemetry, supported targets, explicit confirmation and automatic profile switching disabled. Existing 15-minute limit, stop behaviour and cooling safeguards remain. Automatic activation and continuous operation await physical RGB testing. No additional sensor polling.
- SMART authorisation confirmed working on the original test SteamOS computer (user report); other drive/controller combinations remain unverified.

## v1.9.0-beta.3 — SMART authorisation and multi-sensor temperature lighting
- Health: denied SMART access exposes an explicit per-drive authorisation button, also accessible from Settings → Authorisation. Retry uses trusted system smartctl through polkit only after an ordinary read is denied. Fixed read-only arguments, detected block device validation, bounded timeout; no saved credentials, permission changes, automatic prompts or reusable application privilege. Missing polkit, cancellation and failure remain unverified.
- Temperature lighting: each selected compatible RGB device/channel has an independent source and brightness. All required readings and target identities must be valid before applying changes. Per-target 30-second rate limit, 15-minute supervised session, no profile automation, fan or LCD changes. Rules remain in the interface session only; no automatic restart. Last applied colours remain after stopping. Physical validation remains outstanding.

## v1.9.0-beta.2 — Storage health and selected temperature lighting
- Health: manual read-only drive discovery and SMART observations via optional smartctl. NVMe composite temperature can also be read via Linux hwmon. Missing tool, access or supported telemetry remains unverified. No self-tests, automatic installation, privilege escalation or disk writes; standby checks depend on the drive/bridge.
- Temperature lighting: select individual initialized NZXT channels and detected compatible OpenRGB devices. Only selected targets receive colour changes; no automatic fallback to all lights. Existing 15-minute session and 30-second update limits remain. A stopped session retains its last colours. No cooling or LCD changes. Physical compatibility still needs verification.

## v1.9.0-beta.1 — Combined beta foundations (v1.8.88–1.8.92)

- Temperature-responsive lighting: opt-in supervised 15-minute sessions, existing telemetry, rate-limited colour changes, no cooling or LCD brightness changes. Stop on invalid data or manual profile operation; last colour retained.
- Static LCD designer: preview a snapshot or custom text, load the PNG into normal display controls, explicitly apply. No continuous updates or new LCD driver support.
- Daily scheduled lighting profiles, including overnight intervals; assigned running applications and games take priority. Existing automatic switching must be enabled. No automatic cooling.
- Three new isolated simulation scenarios: fan stall, missing sensor and mixed coolers. The simulator remains compatibility-only, not a full replacement for the dashboard.
- One native tray profile chooser instead of duplicate submenu and chooser.
- Single-instance guard covers non-demo headless starts too. No changes to GPU watchdog limits. Beta testing guide included; local candidate, not independently security-audited or publicly released.

## v1.8.87 — Validation, recovery and local inventory (combined v1.8.83–1.8.87)

- Health shows separately labelled GPU sensors and driver-reported hwmon max, critical and emergency thresholds when exposed. The conservative 90°C memory/hotspot baseline and independent experimental watchdog limits are unchanged. No new memory-driven fan writes or load approval.
- Recorded session summaries recompute sample counts, threshold duration and observed load intervals. Compare up to 30 saved recordings in System Health; missing identity or different driver evidence is flagged. No report automatically approves cooling. Notifications are bounded to the current session, not native tray alerts.
- Optional startup profile lighting only, after existing startup paths complete. Game/application automation takes priority. No automatic custom cooling or new LCD writes. Long telemetry gaps end recording and prompt verification; monitoring resumes normally, not a new automatic fan recovery procedure.
- Local JSON backup of profiles (including embedded LCD graphics), assignments and validated safe UI drafts. Automatic switching is disabled on import; credentials, saved approvals, GPU drafts and startup settings are excluded. Stage import up to 6 MiB for next full launch; previous data backed up first and filesystem errors attempt rollback. Larger backups are export-only in this screen. No standalone LCD or full configuration backup.
- On-demand dependency status with existing explicit repair tools, and read-only inventory (CPU, memory, GPU, motherboard, storage, OS/kernel, selected cooler information). No trusted remote update source is configured, so online update checks/downloads are not provided. No SMART status claimed.
- No extra scheduled hardware requests; driver limits share existing GPU telemetry reads. Physical testing, native UI and sleep/recovery validation remain outstanding.

## v1.8.82.20 — Gaming session recording and application profiles

- Monitoring graphs for labelled GPU core/hotspot/memory, fan/pump RPM (including exposed case-fan channels) and duty, CPU/GPU load and GPU power, where exposed. Missing readings are not estimated.
- Start/stop recording, per-session statistics, observed health warnings and watchdog status transitions, and JSON copy/local file export. Session data is held in memory; export before exit. Bounded to two hours / 2,400 samples; switching GPU stops recording. No changes to hardware or watchdog limits.
- Optional running application selection in the profile editor; exact executable paths and exact Wine program paths where exposed. No commands executed, no broad name matching. Conflicting assignments leave lighting unchanged. Automatic switching remains lighting-only, opt-in; manual application is unchanged.
- Native Qt interface and physical device validation remain outstanding.

## v1.8.82.19 — Visible cooling watchdog

- Settings → Cooling → Cooling watchdog explains existing GPU safety limits, independent session and background service, lease expiration, telemetry checks, conflict handling and recovery limitations. The status view mirrors existing reports without additional hardware polling or privilege requests. Missing and stale reports are not proof of factory recovery.
- GPU watchdog details adapt to hardware detection while retaining active or unresolved recovery information. Other fan groups are not claimed to have independent watchdog protection. No changes to watchdog limits, cooling commands or gaming-load permissions.
- First gaming baseline: stop custom GPU cooling and restore factory automatic cooling, use running coolant-based radiator/case fan profiles, and confirm physical cooling operation. A baseline on factory GPU cooling does not validate custom GPU profiles.

## v1.8.82.18 — Universal cooler discovery, simulation, compatibility reports and version changes

- Existing liquidctl discovery recognises candidate Corsair, ASUS, EVGA, MSI, Lian Li, Aqua Computer, Asetek and NZXT cooler families; a family match is not proof of feature support. Existing NZXT control paths remain unchanged.
- Settings → Hardware → Cooler compatibility provides an explicit read-only scan, optional targeted status for an unambiguous non-NZXT model, and native hwmon fan RPM enumeration. No new writes, sudo, initialization, pump, LCD, or zero-RPM commands are added. Missing permissions/telemetry are reported as unknown or unavailable. Stop competing cooler software and active tests before probing.
- Separate compatibility simulator offers nine scenarios with no physical probes, configuration writes or control commands; it previews compatibility reports, not the entire live dashboard. Existing full demo mode remains available. Simulation is never evidence of physical validation.
- Compatibility reports provide per-feature status, available telemetry and kernel version, with explicit local JSON export or copy. Review before sharing; no automatic upload. Reports omit raw command output, hardware paths, serials and profiles.
- Settings → Version changes includes the bundled release history. Previous internal paths, preferences and saved profiles are retained.
- Development rule: adapt every new feature to detected capabilities; keep recovery accessible, preserve absent-device settings, distinguish unknown from absent, require documented drivers and physical validation before enabling new cooling writes or unattended operation. See https://github.com/liquidctl/liquidctl and https://docs.kernel.org/hwmon/sysfs-interface.html for driver documentation. Physical verification remains outstanding.

## v1.8.82.13 — Hardware-adaptive profile editor

- Profile creation/editing hides unavailable lighting, GPU, supported radiator and case fan groups and LCD controls using existing capability detection and the Dashboard automatic hiding preference. Unknown detection is not treated as confirmed absence. Hidden options in existing profiles are retained; newly created profiles omit hidden cooling groups and do not capture unavailable LCD graphics. Disable automatic hiding to configure portable profiles deliberately.
- Profiles may opt out of lighting, including its linked LCD brightness operation; manual cooling/display and game assignment paths remain unchanged. Older profiles retain their saved settings. Manual application skips confirmed absent or unavailable cooling groups without editing the saved profile; remaining groups use the existing authorisation and cooling validation. Support for non-NZXT coolers is not inferred from detection alone.

## v1.8.82.12 — Unified profile editor

- Create profiles from the dashboard or Settings → Profiles, and edit saved profiles (including protected Default) with independent system-wide lighting, cooling groups, optional minimum duties, Zero RPM threshold, optional capture of the last applied Kraken graphic and LCD brightness, and multiple optional Steam game assignments.
- Existing profiles are prefilled from saved values. New profiles start from current dashboard selections. Saving does not directly apply hardware settings or enable automatic game switching. Reassigning a game from another profile requires confirmation. Existing automatic Steam switching remains lighting-only.
- The existing display image is preserved when editing unless explicitly capturing the currently applied graphic. Individual custom fan curves and per-device lighting are not included in this profile format.

## v1.8.82.11 — Visible System-wide cooling heading

- Fix the title updater to target the visible summary after dashboard panels are converted into expandable details. The heading follows the selected preset, including restored preferences, whether the panel is open or collapsed. No cooling commands are sent.

## v1.8.82.10 — Cooling headings, individual lighting and standalone setup

- System-wide cooling heading reflects the selected preset, including restored preferences. This is a selection indicator, not confirmation of hardware application.
- Individual lighting has one device/channel selector for NZXT channels and other detected RGB controllers. Existing hardware-specific Apply controls remain independent; unavailable devices retain troubleshooting access.
- Setup wizard is a standalone modal with step navigation, standard hardware rescan, cooling/lighting/display preference drafts and review. Finish saves preferences, optionally saves Default after confirmation, and never applies cooling or enables detectors. Existing LCD graphics remain unchanged.

## v1.8.82.9 — Health, monitoring, setup and branding

- System Health provides advisory read-only observations based on fresh sensor samples and known conflicts. Unknown readings remain unverified; storage health is not implemented. The existing watchdogs are unchanged.
- Monitoring offers 5/15/60-minute session windows and per-sensor minimum, sample average and maximum. Retains at most 1,202 samples and one hour; no additional hardware polling.
- Settings hides confirmed absent hardware sections, while recovery, Diagnostics and unknown hardware remain available. Disable automatic hiding in Settings → Dashboard to reveal controls. No saved preferences are deleted.
- Guided setup is offered on a new configuration; existing installations can open it in General. It guides users to existing settings and does not apply profiles or grant permissions. Completing the guide is remembered.
- System Harbour name, desktop shortcuts, tray, icon and About page updated. The original internal desktop ID, installation and configuration paths deliberately remain compatible to preserve profiles, saved LCD assets and autostart. No migration or data deletion is required. Third-party packages remain independently installed; check their distributed licence notices. This is not a public release.

## v1.8.82.4 — Settings refinement

- Group the nine existing categories into Application, Hardware and Support in a responsive sidebar, with a horizontal category strip on narrow windows. Add a fixed category heading and independently scrolling content.
- Search static setting labels and headings rather than changing diagnostic logs; select the first matching category when the current one no longer matches. Clear search on opening Settings or using a direct category shortcut.
- Add eight direct Diagnostics section shortcuts; group existing approval controls into consistent cards without removing consent conditions. Move sensor refresh interval and exit to General. Keep all device recovery controls and saved preferences available, including when detection is inconclusive.
- Interface-only update. No changes to cooling limits, hardware commands, privileges, watchdogs or configuration schema. Native SteamOS testing remains necessary.

## v1.8.82.3 — Efficiency and regression review

- Cache unchanged GPU and radiator fan-curve geometry, including master previews; live telemetry and validation still update normally. Dropdown fallback synchronisation runs at 250 ms instead of 120 ms when the document is visible, with immediate input/change/mutation handlers and a refresh on returning to the window.
- Separate read-only radiator test status from motherboard enumeration. Opening Settings no longer triggers a full motherboard sensor scan every four seconds; the existing Refresh motherboard button explicitly requests a fresh inventory. Background status polling waits for completion before scheduling its next request.
- Skip duplicate control preference disk writes while retaining atomic writes for changed settings or a missing file. Avoid serialising/deserialising profile summaries solely to copy them. Keep existing log size limits without repeatedly joining the entire log for eviction. Read only the aggregate CPU stat line and stop parsing memory fields once both required values are found.
- No changes to GPU watchdogs, USB device identity checks, calibration thresholds, cooling intervals, hardware access or automatic profile policies. This is a targeted code audit and simulated regression pass, not an on-device performance benchmark. Remaining opportunities: profile/status request consolidation, GPU diagnostic reads, splitting the large HTML/JS module, and on-device CPU/RAM/USB profiling.

## v1.8.82.2 — Adaptive dashboard and monitoring foundations

- Preview branding in the main window; the existing NZXT Controller installation directory, desktop launcher, configuration paths, profile files and saved LCD assets are deliberately unchanged. This is not yet a public release or a full migration to a new application ID.
- The shared read-only capability module distinguishes available, unavailable, absent and unknown hardware. Existing dashboard auto-hide preferences now also hide confirmed absent or monitoring-only GPU controls, absent lighting groups after a successful SDK scan, and unavailable system-wide cooling groups when no supported cooling device is present. Missing permissions or failed scans are not treated as confirmed absence. Active GPU recovery controls remain available; all Settings, authorisation and diagnostics remain accessible. The hardware capability summary is in Settings → Hardware. Use existing hardware scan controls after device changes; no new automatic USB/SMBus probing.
- Monitoring page reuses existing GPU/CPU and NZXT sensor polling. CPU utilisation is derived from aggregate `/proc/stat` counter deltas (first sample unavailable); RAM uses `MemTotal - MemAvailable`. Available GPU temperature, load, power and fan RPM and fresh Kraken coolant/pump/fan readings are shown. Missing data is shown as a dash. Temperature history is limited to 120 samples/six minutes, in memory only; GPU history clears when changing selected GPU. No new hardware control or background service. Demo CPU/RAM data is simulated.
- All existing cooling limits, permissions and manual profile behaviour are unchanged. Gaming-load validation, automatic startup cooling, expanded motherboard control, complete adaptive Settings, health centre and new manufacturer drivers remain future work. Real-device and native window testing still required.

## v1.8.82.1 — RGB connection, GIF startup reuse and tray profiles

- The native tray menu preloads named profiles and refreshes outside the visible menu; selection uses the same authorised Apply path. A separate native Choose hardware profile dialog and dashboard fallback remain available.
- On a recognised SDK disconnect, retry once on a listening server. A crashed managed server may restart once per app session only with unchanged previously verified detectors, no competing process, and a successful fresh SDK inventory. No other process is killed. Connection state is exposed in Diagnostics.
- Repaired Kraken GIF uploads keep a private receipt for the last acknowledged slot. Startup reselects that slot only when the same USB attachment, file/options and full slot metadata match. Metadata is not a payload readback; verify playback. Otherwise the saved graphic remains available for explicit Apply, with no new allocation during startup. No occupied slot is erased. Existing GIFs need one manual upload to establish a receipt; reboot or reconnect invalidates it. Explicit uploads still use new empty slots.
- No cooling policy changes. Native tray, real USB and RGB recovery need hardware validation.


## v1.8.82 — Calibration, CPU radiator experiments, motherboard detection and tray profiles

Combined development package for the planned v1.8.79–82 work. Existing cooling profiles, authorisations, lighting and display controls remain intact. No new drivers, permanent administrator access, or automatic cooling at startup.

- **Settings → Diagnostics → Fan calibration:** supervised idle calibration for initialized Kraken radiator fans and individual compatible NZXT case fan outputs. Start with physically running fans and approve low-duty/static testing and wiring as applicable. Steps 100, 60, 50, 40, 30, 25, 20, 15% request duty and sample RPM twice. Stop at missing/zero RPM; request full speed and check reported RPM at the end. The result is the lowest *requested* duty with reported rotation, not a guaranteed RPM, actual applied duty or reliable cold-start threshold. Reapply normal cooling afterwards. GPU qualification uses existing 60/50/40% static tests, with factory reset after each; it does not test below 40%. Calibration does not automatically alter presets or persist a hardware minimum.
- **Settings → Cooling → CPU & combined radiator cooling:** opt-in, up to 10-minute supervised test with a 40–100% base duty. CPU-responsive uses an earlier boost than combined. Both retain a native coolant curve (at least 80% at 40°C, 100% at 45°C) and keep the pump unchanged. The worker polls recognised CPU/package, coolant, pump and radiator fan telemetry; missing readings or temperature limits request full-speed recovery. Stop the test before normal radiator profile changes, or use maximum cooling to stop it. No startup or game automation; no saved profile integration. If the process is killed, the last coolant curve remains; full-speed recovery cannot be guaranteed. Actual fan response under CPU load is unverified; keep the PC idle during testing.
- **Settings → Diagnostics → Motherboard fans:** read-only detection of recognised motherboard fan sensors. Optional three-second maximum-speed test only for documented Nuvoton hwmon outputs already in automatic mode with nonzero RPM and writable mode attributes; explicit case-fan wiring/static-test approval is required. It requests mode 0 (maximum speed), checks RPM, then restores the previous automatic mode. A forced process termination may leave full speed selected. No unsupported driver loading, direct embedded-controller access, privileged writes or permissions changes. No motherboard fan curves or System-wide profile integration yet. The Linux driver reference is https://www.kernel.org/doc/html/next/hwmon/nct6775.html .
- **Qt system tray:** named hardware profile submenu, selected profile indicator, lighting off and normal open/exit commands. Quick profile application uses the existing UI authorisation and recovery paths; a tray notification reports the resulting status. Requires the standalone Qt renderer; native tray behavior must be checked on SteamOS.
- Software tests are simulations, not proof of physical cooling; keep v1.8.78 as a backup and use factory automatic cooling for gaming until load validation is completed.

## v1.8.78 — Complete hardware profiles

- Manually saved profiles capture the last successfully applied Kraken image, GIF or coolant mode, and the selected LCD brightness. Apply the graphic first, then save a named profile (including Default). Existing profiles keep their settings and acquire display data when resaved on a connected Kraken.
- Display data is stored privately in the profile file; graphic bytes are not included in profile polling or browser save requests. Total profile store is limited to 60 MiB. The saved display is applied only to a matching initialized Kraken, with the existing LCD repair gates. Lighting, display and cooling failures are reported separately. Display brightness is applied after system-wide lighting so the independent value takes precedence.
- Automatic Steam switching remains lighting-only and cooling is not automatically applied at startup. No changes to cooling safety limits or administrator privileges.
- Profiles heading uses the same colour, size and weight as the other dashboard panels.

## v1.8.77 — Profile summary and Default protection

- The dashboard summary follows the current System-wide cooling selection, including after restoring preferences. If the selected saved profile contains a different preset, both are labelled explicitly. Apply continues to load the saved lighting and cooling configuration; save the desired settings in Settings → Profiles to update the profile. The summary describes the selection, not verified hardware state.
- Default cannot be deleted from the UI. Backend saves omitting Default preserve its existing custom settings rather than recreating factory values. Explicit edits to Default remain supported.
- No cooling hardware commands, authorisation requirements or thermal safety limits changed.

## v1.8.76 — Remembered authorisation, LCD display and consistent graphs

- Authorisation checkboxes are restored automatically when Remember my authorisation selections is enabled; the repeat session-confirmation button is removed. Explicit GPU selection changes invalidate relevant saved approvals. Review or clear approvals after changing hardware, fan wiring or test conditions. The fresh OpenRGB hardware compatibility attestation and actual OS administrator credentials are not persisted; no hardware cooling is applied just by restoring preferences.
- LCD brightness is on the main Kraken display panel again; orientation stays in Settings.
- GPU, radiator and System-wide temperature-dependent curve previews share the GPU graph renderer, axis styling and point sizes, using their respective sensor temperature ranges. The active GPU overlay is retained.
- After an accepted LCD image/GIF command, a private local `lcd-display.json` (separate demo file) retains the original asset and preparation settings, up to 5 MiB. Successful coolant display selection replaces it. The asset and mode are restored in the UI without choosing the source file again. Automatic startup initialization attempts to reapply the last display to the same detected model only after successful Kraken initialization and applicable LCD repair approval. Failed uploads do not replace the previous saved asset. Actual LCD playback cannot be verified from acknowledgments alone. If automatic initialization is off or repair is not approved, use Apply display manually after setup. Existing installations must apply their image/GIF once in this version to populate the cache.
- Cooling limits, supervisor requirements and recovery controls are unchanged. Saved approvals are user preferences, not proof of current fan wiring or physical safety.

## v1.8.75 — Interface refinement

- Compact numeric live cooling, automatic single-GPU selection, Settings category search, and simpler profile controls.
- Advanced GPU minimum/Zero RPM and driver controls, firmware tools, LCD brightness/orientation and saved lighting restoration moved to Settings.
- Individual GPU curve floor editor validates draft points before allowing Apply. Legacy settings remain readable.
- No hardware backend or thermal limits changed. Physical and SteamOS visual testing remain required.

## v1.8.74 — Linked Zero RPM profiles

- Selecting Zero RPM requests GPU and Kraken fan stop automatically where supported; the case fan hub remains at the chosen running duty. Individual dropdowns use the same profile name and saved selections are restored without hardware writes.
- Existing System-wide fan-stop/restart authorisation and preflight checks remain required. Known integrated GPUs are excluded from GPU control and displayed inventory. Unknown GPUs are not assumed integrated.

## v1.8.73 — Remember authorisation selections

Settings → Authorisation remembers selected approvals as editable drafts. The user can review and confirm the saved selections in one action each session. Turning the remember option off clears the saved approval draft. The administrator approval preference, LCD repair preference, RAM identification and approved-detector configuration preferences are retained. Actual administrator credentials, live privileges and RGB hardware compatibility confirmation are not saved. No cooling or RGB commands are run merely by restoring settings. Current device selection, supervision, hardware wiring and restart suitability must still be confirmed; existing thermal limits and runtime permission checks remain unchanged.

## v1.8.72 — Static fan diagnostics

Settings → Diagnostics → Static fan testing contains the existing supervised GPU test and hold, plus a short radiator test and individual compatible NZXT case-hub output tests. Authorise supervised static testing in Settings → Authorisation first. All-fans testing runs the selected GPU, Kraken and populated supported case fan outputs sequentially, stopping on a failure. Tests request 40–100% duty, never write pump settings, and are for idle use only. Radiator testing retains a coolant-based high-temperature ramp and requests full speed afterwards; tested case outputs also finish at full speed. Reapply the normal cooling profile after verifying physical fans. Missing hardware is skipped; RPM alone cannot establish exact duty or physical cooling. NZXT tests use server-side finally recovery, not a separate crash watchdog; if the server dies, verify cooling manually. No test settings are applied at startup.

## v1.8.71 — Apply combined profiles

All profiles now include lighting and System-wide cooling. Existing lighting-only profiles gain the Balanced cooling defaults without changing their lighting or game assignments. Saving a profile captures the current master cooling settings, including selected groups. Manual Apply runs lighting then the existing authorised System-wide cooling path, updates individual cooling controls for successful commands and reports partial results. Missing required authorisation disables Apply with a Settings tooltip. Automatic Steam switching remains lighting-only; no automatic cooling at launch. Existing hardware and idle-testing limits remain unchanged. Commands are not atomic, and physically verify fans.

## v1.8.70 — Consistent cooling controls

GPU, radiator and supported case fan panels now use a Cooling control dropdown with shared Zero RPM, Quiet, Balanced, Performance and Maximum cooling choices, plus device-specific options. Zero RPM is displayed as a running fallback when fan stop is unavailable or not requested. Case fan control remains fixed duty. Applying System-wide cooling updates the individual radiator and case controls after their respective command/status checks, and selects the GPU curve for supervised verification. Failed GPU verification restores the previous editable draft, not an assertion that previous cooling is active. Presets and duty values are remembered as editable drafts, not hardware readback. The GPU watchdog, existing authorisation, driver limits and idle-only restrictions remain in effect. No new motherboard fan control.

## v1.8.69 — Remembered controls and lower fan duty

The local `controls.json` (separate demo file) remembers editable lighting, cooling, selected profile, display and monitoring controls automatically. A valid GPU draft is restored only for a matching PCI address and GPU name after discovery and revalidation. Preferences are not hardware readback, and restoring them does not apply cooling; Apply and fresh safety confirmations remain required. Administrator credentials, live approval, session state and uploaded LCD files are not saved. Existing saved profiles, startup preferences and dashboard layout are retained. A normal close uses best-effort flushing in addition to saves while editing; abrupt termination can lose the latest unsaved change.

System-wide minimum running duty and individual GPU curve, radiator curve and supported NZXT case fan controls accept 15–100%, subject to driver limits and existing authorisation. GPU static test/hold retains the 40% safety floor, and all GPU custom cooling remains supervised idle-only. Radiator settings below 40% require low-duty authorisation (or explicit system-wide authorisation), valid coolant and pump readings and a fan-response check; unsafe readings request full-speed recovery. Case fan commands below 40% require positive readable RPM on selected outputs before and after the command; sync requires all three populated outputs, otherwise use individual channels. Missing or stopped readings after applying request full-speed recovery. Fan models/controllers can clamp or stall at low duty, and these checks cannot guarantee physical rotation or sustained/restart behaviour. Keep the pump unchanged, monitor the actual fans while testing and use known-good cooling under load. Motherboard fan control is unchanged. The 15% value is a requested duty, not an RPM guarantee.

## v1.8.68 — Dashboard diagnostic text cleanup

Duplicate GPU/radiator telemetry, detailed GPU response, system-wide cooling report and RGB SDK mode details are in Settings → Diagnostics → Dashboard status & technical notes. Main dashboard retains concise results, current temperatures and RPM, active profiles, authorisation tooltips, warnings and stop controls. The full cooling report also remains in the progress dialog. No hardware commands, profile data, approval gates or thermal limits changed.

## v1.8.67 — Combined profiles

The dashboard now has a Profiles panel above Lighting and Cooling. Default is always available, with solid purple lighting at 100% brightness and the Balanced system-wide cooling preset (hardware-derived defaults, no radiator fan stop). Existing lighting-only profiles and Steam assignments are preserved; an existing Default retains its lighting and gains Balanced cooling if missing. In Settings → Profiles, save the current system-wide lighting and optional cooling preset, included cooling groups, minimum duty sliders and radiator stop settings. Enter Default to update it; it cannot be deleted. Applying a combined profile manually uses the existing system-wide cooling path and current authorisation, hardware detection and watchdog checks. A profile cannot save or grant authorisation. Cooling group results are reported independently of lighting. No cooling is applied at startup or by automatic Steam game switching, which remains lighting-only. Selecting a profile alone does not apply hardware changes. Saved presets are not exact individual-device custom curves. The pump is not changed, motherboard fan support is unchanged, and GPU cooling remains supervised idle testing only.

## v1.8.66 — Single Settings entry

Removed the two remaining dashboard shortcuts to Authorisation and Cooling settings. The header Settings button is the sole dashboard navigation button into Settings. Internal Settings shortcuts, first-run setup, disabled-action tooltips, safety warnings and immediate stop/recovery controls are unchanged.

## v1.8.65 — Dashboard consistency

Live cooling includes selected GPU fan RPM (zero is valid; missing or stale data is unavailable). Lighting profile management moves to Settings → Profiles, startup preferences to General, and animated GIF compatibility to Display. Individual lighting groups external device and NZXT fan lighting. Dashboard disclosures remember their state in the controller’s dashboard preferences. Optional automatic hiding uses a successful NZXT scan and detected capabilities; failed scans do not hide hardware and GPU recovery controls remain accessible. Existing cooling commands and permission checks are unchanged.

## v1.8.64 — Authorisation tooltips

Disabled cooling actions show the missing approval on hover or keyboard focus, with directions to Settings → Authorisation. The GPU and System-wide inline approval reminders are removed; genuine hardware errors and safety warnings remain. Radiator and case-fan buttons reflect existing backend approval requirements before submitting. Emergency full-speed and factory recovery actions retain their existing gates.

## v1.8.63 — Cooling authorisation cleanup

The combined System-wide cooling confirmation is displayed as a grouped checklist under Settings → Authorisation, with radiator wiring, restart-tested fan-stop conditions, case-fan-only outputs and supervised GPU approval explicitly listed. Detailed fan-stop confirmation wording is no longer repeated on the dashboard; the actual fan-stop option, restart threshold, authorisation shortcut and concise status remain. Existing confirmation IDs, action gates, thermal safeguards and emergency controls are unchanged.

## v1.8.62 — Centralised authorisation

Settings → Authorisation groups GPU, system-wide, radiator, case fan, background GPU, RGB and LCD approval preferences. Dashboard controls link to the settings page. GPU diagnostics remain in Diagnostics only (no duplicate shortcut in Cooling). Master GPU cooling now requires explicit remembered administrator approval rather than enabling it automatically. Existing action confirmations, safety limits and immediate stop controls remain.

## v1.8.61 — Centralised diagnostics

Settings → Diagnostics is the single home for hardware scans, installation checks and repair, manual device status and recovery, RGB inventory and SDK checks, LCD troubleshooting, GPU capabilities and reports, and the developer console. Hardware keeps startup, device selection and desktop preferences; RGB keeps detector approval and backend configuration; Display keeps monitoring interval and rotation correction. Shortcuts lead to Diagnostics. Existing controls and approvals are preserved; factory GPU recovery stays in Cooling and immediate stop controls remain on the dashboard. The duplicate GPU cooling telemetry card is removed from the dashboard; detailed per-GPU readings are available in Diagnostics. Live cooling remains the numeric overview. Dashboard preferences ignore the retired GPU telemetry card and support the existing System-wide cooling panel. No change to hardware commands or thermal safety limits.

## v1.8.60 — GPU settings organisation

Settings → Cooling now contains factory recovery and advanced GPU controls. Settings → Diagnostics contains GPU troubleshooting and the existing developer console. The main GPU panel keeps everyday controls, safety authorisation, status, a Cooling settings & recovery shortcut and immediate stop buttons for active supervised/background cooling. The settings dialog shows the selected GPU and mirrors cooling feedback. Hardware commands and safety limits are unchanged.

## v1.8.59 — GPU cooling layout

The GPU panel now groups device and mode selection, cooling authorisation, mode-specific controls, and always-visible factory recovery. Curve presets and the graph are shown first; point editing and firmware reading are collapsible. Advanced settings contain saved profiles, experimental minimum duty, individual resets and the optional background service. Diagnostics and report tools have their own collapsible section; active status, service status and cooling results remain visible. Existing action IDs, backend, thermal limits, idle-only restrictions and the right-hand temperature overview are retained. No changes apply automatically.

## v1.8.58 — Radiator stop threshold slider

System-wide cooling and the individual Kraken fan-stop control now use a 25–30°C slider in 1°C increments (default 28°C). The displayed value and requested curve update immediately; hardware changes still require Apply. The backend rejects out-of-range stop thresholds. Restart at the next whole degree, opt-in, running-duty limits, pump checks and high-temperature protection remain unchanged. Existing firmware settings are not automatically rewritten on installation.


## v1.8.57 — Cooling interface refinements

System-wide cooling duty controls are keyboard-accessible sliders with visible percentages, preset defaults and detected GPU limits. Selecting another preset resets the sliders; maximum cooling remains locked at 100%. The right-hand Live cooling Overview shows numeric radiator coolant, selected GPU hotspot and CPU temperatures, with stale or missing readings replaced by a dash. Fan curves retain requested/active curves without live temperature markers. No cooling backend or safety limits changed.

## v1.8.56 — Live cooling telemetry

System-wide cooling previews now show measured GPU hotspot/duty/RPM, coolant temperature and radiator RPM, and case fan RPM where available. The radiator panel also shows a separate CPU temperature scale using recognised AMD/Intel package sensors; missing or stale readings are labelled unavailable. CPU temperature is monitoring only: the Kraken hardware curve remains coolant-controlled and pump protection is unchanged. No new dependencies, privileges or cooling writes.

## v1.8.55 — Dedicated System-wide Zero RPM preset

Zero RPM is now a separate preset rather than a Quiet checkbox. It requests GPU Zero RPM when the driver exposes editable support, otherwise uses the Quiet running curve where supported. Quiet itself requests GPU Zero RPM off. Case fans remain at a configurable fixed running duty (40% default for Zero RPM) because safe hub fan-stop is not implemented. Optional Kraken radiator fan-stop uses the existing firmware coolant curve, 20–32°C stop threshold (28°C default), 40% or greater restart duty, at least 80% at 40°C and 100% at 45°C. Explicit opt-in requires restart-tested radiator fans and correct wiring; live preflight requires valid coolant, running pump and radiator RPM. Missing/unsafe post-apply telemetry requests full-speed recovery. Intentional stopped fans below the threshold are not treated as a fault. The GPU and radiator are linked by preset selection, not a shared temperature or RPM trigger. Pump and motherboard fans remain unchanged. The app does not independently supervise radiator fan restart continuously; physically verify it, and retain factory cooling for gaming. Other presets and existing GPU watchdog limits unchanged. All new tests use simulated devices; no physical hardware test performed.

## v1.8.54 — System-wide cooling curves and Quiet Zero RPM

Quiet requests GPU Zero RPM where editable (optional checkbox). Other presets request it off. The master panel previews GPU hotspot and Kraken coolant curves and fixed case duty, and allows separate running-duty overrides within the existing safe ranges. Blank fields use preset values; Maximum ignores overrides. These are duty percentages, not guaranteed RPM. Curves preserve high-temperature anchors and remain idle-only. For a GPU with a genuinely absent Zero RPM interface, supervised curve-only fallback makes no Zero RPM writes and requires sustained spinning telemetry; read-only or unreadable interfaces are not bypassed. A cool Zero RPM stop with valid stop threshold and zero PWM/RPM is allowed in a supervised hold but labelled restart unverified. The watchdog retains temperature and utilisation cutoffs and requests factory recovery if the fans fail to restart above its conservative margin. No new hardware controls or gaming/boot automation. Motherboard headers and pumps remain unchanged. Physical restart and recovery require testing.

## v1.8.53 — System-wide cooling naming

The whole-PC master panel is now called System-wide cooling, matching System-wide lighting. The optional GPU-only service is labelled Background GPU cooling under Advanced. No cooling logic, permissions, safety limits or device support changed.

## v1.8.52 — Whole-PC cooling profiles

Choose Quiet, Balanced, Performance or Maximum cooling in the Cooling dashboard. Select the GPU, Kraken radiator and/or NZXT PWM case fan hub, confirm wiring and supervised idle use, then Apply cooling profile. The GPU uses the existing supervised curve backend with Zero RPM off; radiator uses coolant-dependent firmware curves with protected high-temperature points, and case fan hub uses fixed duty (50/65/85/100%). The pump is never changed. The radiator base is 40/50/75/100%; unsupported/uninitialized groups are reported and left unchanged. Motherboard fan headers remain BIOS-managed; no arbitrary hwmon writes. The GPU uses the current selected GPU only. Individual controls remain available. The sequence is not atomic; earlier settings may remain applied if a later command fails, with explicit per-group results. No automatic application on startup and no new privileged service. Prior background GPU service remains under Advanced, including stop for existing sessions. Existing idle limits apply; verify physical fan operation and use factory GPU cooling for gaming. Real multi-device hardware validation is required.

## v1.8.51 — System-wide supervised GPU curve (experimental)

- Select Custom fan curve / presets, disable Zero RPM, enable remembered administrator approval and tick both confirmations. Click Start background GPU cooling (current label). One transient systemd service runs independently of the GUI; no boot service, sudoers change, or LACT dependency.
- Historical limits for this version included 40-second verification, 70°C hotspot, 90°C memory and 70% utilisation. See the current idle-only guidance at the top before testing. The service stops on unsafe telemetry, conflict, suspend/interruption or the two-hour runtime limit and requests factory recovery when safe. It cannot guarantee recovery after a kernel freeze or forced kill. Stop from the app. New authorisation may be required after closing and reopening.
- Only one supported AMD GPU curve at a time. Other cooling controls remain unchanged. If service status or recovery is uncertain, stop the service, restore factory cooling and verify normal operation before load. LACT may remain stopped until reboot/manual restart as before.
- Real SteamOS systemd/Polkit and desktop-mode transitions require hardware validation. Do not game using this experimental service.

## v1.8.50 — Cooling usability and read-only validation

The GPU panel distinguishes the active supervised profile from draft edits. The graph overlays the edited curve, live hotspot/duty telemetry and the last verified active curve; it is not evidence of safe physical cooling. Successful supervised applications save the validated per-GPU preference by default (opt out with the checkbox); profiles still never apply automatically on startup. Experimental minimum PWM is behind Advanced cooling settings. The 60-second hardware/baseline check is read-only, requires factory cooling to have been restored and physically verified by the user, and must be run at idle. It produces a copyable report and aborts at idle limits, on device changes or a cooling operation; it does not verify factory mode or prove cooling under load.

For already verified held curves with Zero RPM selected, the watchdog can distinguish a reported cool idle stop from a duty mismatch. It requires reported zero PWM and RPM, an exposed stop temperature, and a local conservative 3°C margin. This margin is not the GPU's measured hysteresis. Above the restart margin, the existing consecutive mismatch recovery applies. Missing threshold data does not permit this exception. Initial verification still requires a sustained spinning response; no stationary start is considered verified. Static mode and Zero RPM-off curves are unchanged. All existing temperature and utilization limits remain in force. Gaming/custom curve under load is not supported in this release; use verified factory cooling. No independent physical crash/recovery or SteamOS GUI testing has been performed in this build environment.

## v1.8.49 — Supervised temperature-dependent GPU cooling

In GPU fan control, select Custom fan curve / presets (supervised test), choose Balanced, Quiet, Performance or custom points, select the curve's Zero RPM preference (off recommended for the first test), enable remembered administrator approval and tick the safety confirmation. Apply supervised curve stages the requested Zero RPM value and commits the firmware curve using the verified static sequence, without writing automatic minimum PWM. It checks exact curve readback and samples live duty, RPM and hotspot every two seconds for 40 seconds. A held curve requires a sustained measured response, not just stored settings. Duty must be within ten percentage points of the interpolated requested value; static retains the existing five-point tolerance. The elevated helper monitors the held curve, its readback, telemetry, conflicts and the same idle safety limits as static mode. Factory recovery is requested on failure or loss of contact. Zero RPM can be requested but a stopped fan cannot pass idle verification; retry with Zero RPM off. No automatic profile application at startup.

Change static speed or reapply a curve while the corresponding hold is active using the same authorised helper. This requests factory reset first and reruns the bounded verification; it is not a seamless live update. Stop supervised cooling is available for both modes. The prior legacy adjustable minimum remains experimental under Advanced in the mode selector. Profiles save the optional curve Zero RPM preference per detected PCI/device/subsystem identity; older profiles still load. Unsupported hardware must not acquire a hold. All tests are simulated software checks, not actual SteamOS/Qt or GPU hardware validation. Do not game with a supervised curve or static mode until real hardware curve and recovery testing succeeds; use factory cooling under load. A full OS hang, SIGKILL or hardware/firmware failure can prevent recovery. No new system-wide permissions or LACT dependency.

## v1.8.48 — Supervised static control and GPU profiles

The 40-second test remains available. Keep static speed active repeats the verified v1.8.47 sequence and leaves the setting active only after sustained telemetry success. Requires remembered administrator approval, supported AMD firmware limits and Zero RPM control; 40–100% within detected safe limits. Factory automatic is the default UI selection; no profile is applied on launch. Stop static cooling requests factory reset. The separate elevated pipe helper samples every two seconds, with a 60-second renewable UI lease, temperature cutoffs (70°C hotspot while held, 90°C memory if reported), GPU utilization cutoff (70% if reported), and three consecutive bad-duty/RPM samples triggering recovery. Session EOF and normal termination request recovery; a competing controller prevents further writes. The helper cannot guarantee recovery after SIGKILL, OS/firmware hang, missing device, or power failure. Reset command acceptance is not physical verification. Do not game with static mode active. Verify factory cooling before GPU load. No new system service, no permanent passwordless permissions, no LACT dependency.

The custom curve editor includes Quiet (conservative), Balanced and Performance presets, with safety validation and the existing curve commit/readback and 40-second check. The check now considers the first curve point below its temperature. Custom/automatic minimum remain experimental; the ongoing watchdog protects supervised static only. Save/Load GPU profile stores one manual-only preset per PCI/device/subsystem identity in the existing user config directory. Loaded profiles are revalidated and never auto-applied. Stop an active static session before selecting another speed or GPU. Hardware compatibility and real SteamOS administrator, suspend, shutdown, and recovery behavior still require validation.

## v1.8.47 — Bounded static fan diagnostic

Experimental AMD firmware static-speed test (40–100%, idle only). Uses hardware temperature extrema, stages Zero RPM off and does not write automatic minimum PWM. Measures live duty for up to 40 seconds, then restores factory cooling unless a competing controller has appeared. Not a persistent static mode or a proven hardware fix. No LACT dependency. Reference: LACT v0.10.1 AMD controller, https://github.com/ilya-zlobintsev/LACT/blob/v0.10.1/lact-daemon/src/server/gpu_controller/amd.rs (MIT).

## v1.8.46 — Delayed cooling-response recovery

The authorized backend checks for up to 40 seconds, including late fan-duty collapse after initial spin-up. It requests the existing factory cooling recovery once after a sustained mismatch, rather than repeatedly writing settings. The later read-only report respects Zero RPM. Physical cooling and driver compatibility remain unverified; use manufacturer cooling until validated.

## v1.8.45 — Cooling recovery and bounded response check

Restore factory GPU cooling resets the app-managed minimum PWM, Zero RPM and curve attributes (where exposed). Each reset is independent; no global overdrive reset or clock changes. A six-second backend observation checks for a sustained large reported duty deficit with Zero RPM disabled, or an idle thermal limit. If triggered it requests factory cooling recovery and reports the commands/results; sensor telemetry can be inaccurate and physical verification remains required. No repeated forced PWM or background watchdog. If recovery is incomplete, reboot and confirm manufacturer cooling before load.

## v1.8.44 — Adjustable firmware automatic minimum

Select firmware automatic, disable Zero RPM if desired, and apply a moderate minimum (e.g. 30%). Driver ranges are detected; only increases are accepted, with a separate reset action. Compare reported duty and RPM over 30 seconds. Custom curves and minimum PWM select different firmware modes; stored curve points do not establish active mode. Restore the factory minimum and curve before gaming if cooling is uncertain.

## v1.8.43 — Report copy recovery

Fan reports can be viewed and selected even if clipboard access fails. Failed cooling requests also produce a report. The standalone local Qt page permits clipboard writes.

## v1.8.42 — Sustained fan response diagnostics

GPU safety confirmation remains checked for the selected GPU until selection changes or the app is restarted. A 30-second read-only check records curve, Zero RPM, PWM mode, RPM, temperatures and competing services after changes. Copy fan response report shares observations without terminal commands. No automatic repeated writes or new privileged operations. Physical hardware verification is still required.

## v1.8.41 — Optional private GPU authorization session and fan telemetry

Opt in to remember GPU cooling approval for 15 minutes of inactivity. No system permission changes; untick to lock. Fan telemetry is sampled after applying changes; readback does not prove physical rotation. Restore factory cooling and avoid load if fans are stationary. Hardware validation is required.

## v1.8.40 — Preserve Zero RPM on curve changes
Custom curve commits read Zero RPM before and after, restore it once if changed, and verify both settings. Factory reset remains an explicit exception. Hardware validation is required.

## v1.8.39 — Automatic Zero RPM and live feedback

Select the GPU and tick the supervision confirmation. Changing the Zero RPM checkbox immediately requests the driver change, with administrator approval when necessary. No separate Apply button is needed. The checkbox refreshes from actual driver state after success or failure and during normal monitoring. The live RPM sensor is separate from the firmware flag; 0 RPM is not proof of a stationary fan. Zero RPM is independent of custom curve support. Unsupported devices remain read-only. Existing thermal limits, LACT opt-in, rollback and driver readback remain. No automatic boot changes or persistent privileged writes. Hardware validation is still required.

## v1.8.38 — LACT takeover and portability checks

The GPU panel now detects known competing processes and the system lactd.service. Select the automatic LACT stop checkbox and confirm the curve to authorize stopping that service during application. No service is disabled or uninstalled. Other competing tools remain a blocking warning. On successful takeover LACT stays stopped until manually restarted or booted again (if enabled); restore the factory curve before `sudo systemctl start lactd.service`. On failed application the program attempts to restart LACT. This is not a crash watchdog or automatic restoration on exit. On another computer install from the extracted ZIP; do not copy hardware-specific settings. Unsupported GPU drivers remain monitoring-only. Physical cooling and real SteamOS installation remain to be tested.

A local desktop browser interface for supported NZXT USB controllers and Kraken coolers. Python 3 standard library; existing liquidctl installation supported. This is not NZXT CAM and is not affiliated with NZXT.

## v1.8.36 — Visible GPU apply results and readback diagnostics

Apply uses the existing explicit safety checkbox rather than an additional native confirmation popup. The editor explains why Apply is disabled, displays requests/results next to the buttons, and logs the selected PCI address, requested points, before/after curve and read-only fan observations. Read current curve fetches fresh telemetry. Zero RPM settings are observed, never changed. No fixed PWM or additional driver changes. Readback does not prove physical fan response. Known GPU names use exact subsystem IDs where available.

## v1.8.35 — GPU firmware curve readback safety

Invalid current firmware points (including all-zero values) stay in diagnostics, not the curve editor. If the driver reports valid writable limits, the editor shows an unapplied suggested curve. Invalid ranges still disable editing. The Apply button also checks the curve safety limits before sending a request. No automatic fan changes are made.

## v1.8.34 — Desktop login, tray and guided AMD setup

- Settings → Hardware → Desktop: **Start at desktop login**, **Minimise / close to system tray (Qt window)**, **Start in tray at login**. The XDG autostart entry is per-user, opt-in, and removable by unticking it. This is desktop login, not a privileged boot service or a guarantee of Steam Gaming Mode startup. Preferences are stored locally. Without Qt or a system tray, the app opens visibly; ordinary taskbar minimisation remains available. Closing the fallback browser window stops the backend. With the tray enabled, use its menu to reopen or exit the controller. Exit controller stops monitoring and game-profile switching. A normal duplicate launch requests the existing Qt window instead of starting another backend; the fallback renderer may require reopening from its taskbar.
- GPU fan control → Enable GPU fan control: SteamOS-only experimental module setup, requiring explicit administrator approval. It reads the current amdgpu mask, enables only bit 0x4000, refuses existing conflicting module/boot options, and creates only `/etc/modprobe.d/99-nzxt-amdgpu-overdrive.conf`. Does not edit GRUB, rebuild initramfs, change root read-only status, reboot, or apply any overclock/fan curve. If SteamOS loads AMDGPU from the initramfs the setting may not take effect. If the filesystem is read-only setup fails without changing it. Reboot manually and check diagnostics. Remove app driver configuration deletes only the recognised app-created file; restore the factory curve before removing the option if supported. Updates may remove this file; no automatic reapplication. Other distributions remain manual. See https://github.com/ilya-zlobintsev/LACT/blob/master/docs/Overclocking-(AMD).md and https://wiki.archlinux.org/title/AMDGPU#Boot_parameter.
- Native Qt and physical SteamOS boot behavior require testing. No changes to the approved RGB detector workflow, lighting profiles or firmware curve safeguards. Fixed GPU fan-speed override remains unsupported.

## v1.8.33 — Model-specific lighting and GPU setup guidance

- Hide and reject marquee-3 and super-breathing on the NZXT 2023 RGB Controller (liquidctl 1.16 does not implement these modes for this controller). Other supported controllers retain their existing effects. Unsupported old presets are ignored when loaded; no automatic substitute is applied.
- GPU fan diagnostics now calculate and display the boot parameter that enables only the missing AMD OverDrive feature bit. Copy it for distribution-specific setup. The application does not change boot configuration, graphics drivers, initramfs or system permissions. Reboot and check the firmware fan-curve interface before applying a curve.
- Sources: https://github.com/liquidctl/liquidctl/blob/v1.16.0/liquidctl/driver/smart_device.py and https://wiki.archlinux.org/title/AMDGPU#Boot_parameter.

## v1.8.32 — GPU fan capability diagnostics

- Cooling → GPU fan control → Fan control diagnostics reports the selected PCI device, kernel, AMD OverDrive feature bit, firmware curve path, permission mode, raw curve/limits and any read error. Copy the report for troubleshooting. No driver or configuration changes, and no expansion of writable control eligibility.
- On RDNA3/4, driver OverDrive capability may be necessary for firmware fan control; this is not equivalent to applying an overclock. Do not change the feature mask automatically. See https://docs.coolercontrol.org/devices/gpus and https://docs.kernel.org/gpu/amdgpu/thermal.html.

## v1.8.31 — AMD firmware GPU fan curves (experimental)

- Cooling → GPU fan control: choose a PCI GPU, load current firmware points or a suggested conservative curve, edit temperatures and duties, apply or restore factory curve. Supported AMD devices only; NVIDIA/Intel and unsupported AMD devices remain monitoring-only. No direct fixed PWM or zero-RPM override. No GPU writes at startup, in demo mode or on Steam profile changes.
- Requires a valid driver-provided `gpu_od/fan_ctrl/fan_curve` with writable attribute and sane limits. New curves use increasing hotspot temperatures and non-decreasing fan duties, at least 30% minimum (or driver minimum), at least 55% at 70°C and 80% at 80°C, 100% by 85°C. Apply only at idle with valid hotspot reading below 75°C. Suggested curve is a conservative example, not hardware-validated. Stop LACT, CoolerControl, CoreCtrl and other fan managers first. Common conflicting processes are checked; detection is not exhaustive.
- Uses existing driver permission or one explicit PolicyKit authorization for the requested operation, without changing permissions or driver configuration. Stages points and commits once; validates readback and attempts firmware reset on failure. Factory reset sends the documented reset command; verify physical operation. A driver failure can prevent reset. Monitor temperatures and RPM on first test. No permanent privileged service. Curves are not reapplied after reboot and not attached to game profiles.
- Physical SteamOS testing is required. Keep v1.8.30 as a rollback package. Reference: https://docs.kernel.org/gpu/amdgpu/thermal.html#fan-curve

## v1.8.30 — Consistent application dropdowns

- Replace native select popups with dark, application-rendered menus. All 20 existing select elements remain the source of truth for values, options and hardware actions. Larger 16px text, full-width rows, scrolling, keyboard navigation, type-ahead and disabled-option handling.
- Menus stay within the window or Settings dialog and follow changes to available devices and profiles. No hardware, driver, permission or profile logic changes. Native Qt/SteamOS rendering still requires a physical test.

## v1.8.29 — Multi-vendor GPU monitoring and readable dropdowns

- Detect AMD, NVIDIA and Intel PCI graphics devices, including multiple devices and those without a DRM card. Show available sensors per device, never fabricate unavailable readings.
- AMD uses existing hwmon/sysfs; Intel uses available i915/xe hwmon sensors; NVIDIA uses the installed `nvidia-smi` utility when available, with supported hwmon fallback. NVIDIA fan percentage is not measured RPM. No driver installation or GPU writes. Intel utilization is not currently sampled; fan curves and fixed fan speeds remain read-only capability checks.
- Native dropdown text is 16px, with dark backgrounds, visible borders and 44px minimum height. The optional Qt window uses a matching dark palette and larger native font. Actual SteamOS popup rendering needs verification.
- No changes to lighting detector approvals, Steam profile logic or NZXT cooling commands. Other Linux distributions and physical NVIDIA/Intel hardware remain untested.

## v1.8.28 — Game profiles and standalone window

- Profiles are saved locally in `~/.config/nzxt-rgb-controller/game-profiles.json` (or XDG config home). Save the selected master effect, colour and brightness, choose a desktop profile, then assign installed Steam games. A manual Steam App ID is also accepted. Set brightness to zero for an off profile.
- Opt-in automatic switching checks same-user processes for `SteamAppId`, samples every three seconds, and requires two matching samples before a transition. It restores the selected desktop profile when no assigned game is detected. Multiple assigned games running simultaneously leave lighting unchanged. A failed apply is not retried continuously. The detector is best-effort; games that do not expose this environment variable, non-Steam games and inaccessible process environments may not be detected. It does not read Steam credentials or contact Steam online.
- Profiles currently store master RGB and LCD brightness only, not individual device effects, graphics, fan curves or cooling settings. Unsupported native RGB effects are skipped as before. Minimise the window while playing: automatic switching runs in the local backend. Closing the standalone window stops the backend, including Kraken monitoring; use Settings → Hardware → Exit controller to explicitly stop it as well.
- The Run launcher opens a standalone window by default, without a regular browser tab. Optional Qt/PySide6 installation is offered during graphical installation (several hundred MB, in the home directory). Qt WebEngine renders the existing local interface in its own window, restricting navigation to the controller. If Qt is unavailable, an installed Chromium/Chrome/Brave Flatpak or Chromium/Chrome executable is used in a dedicated app window. To explicitly use the ordinary browser run `nzxt-rgb-controller --browser`; to install Qt manually run `bash ~/.local/share/nzxt-rgb-controller/install-window.sh`. The app works locally; internet is needed only for optional dependency installation or existing setup downloads. No new root permissions are requested.
- New read-only GPU cooling overview identifies AMD GPU sensors and checks native firmware fan-curve and zero-RPM interfaces. No GPU fan-control writes, fixed-speed overrides or permission changes are included yet. GPU curve support and the native window need physical SteamOS testing. Keep firmware fan control enabled until capability and safety are confirmed.
- Existing RAM/GPU detection, liquidctl and OpenRGB commands remain unchanged; dashboard visibility includes the two new panels.

## v1.8.27 — One fan lighting panel

Channel selection, custom lighting and saved lighting share one expandable card and one Dashboard visibility setting. Older partial visibility preferences show the combined card if any of its former sections was visible; hiding it saves all three legacy flags together. No hardware commands or backend changes.

## v1.8.26 — Simpler fan lighting

Removed the duplicate Quick colours panel and its dashboard visibility option. Custom lighting retains solid colour, animation effects, speed and Lights off; channel selection and saved lighting remain available. Existing dashboard preferences are preserved (the retired quickPanel key is ignored). No hardware commands or detection changes.

## v1.8.25 — Shared RGB effects

System-wide lighting adds solid, rainbow wave, breathing and spectrum cycle. Only already detected devices with matching native modes receive requests; unmatched devices are skipped. No detector scans or cooling changes. Native colourless animations may ignore master brightness; the Kraken LCD still uses its native brightness setting. Zero brightness and All off use the original off path. Effect preferences are saved alongside colour and brightness, with old preferences remaining compatible. Manual GPU and RAM suggestion shortcuts have been replaced by automatic setup and inventory review; manual setup and recovery remain available.

## v1.8.24 — Two-column dashboard

- Main controls on the left, lighting preview, selected Kraken image/coolant preview and live cooling readings on the right.
- Less-used fan lighting controls grouped under Fan lighting & presets. Layout controls are in Settings → Dashboard; Exit controller is in Settings → Hardware.
- Existing visibility preferences retained; LCD preview and cooling readings have independent visibility controls. The dashboard stacks on narrow screens.
- Previews are illustrative/selected local files, not hardware image readback. Previously uploaded images are not retrieved from the Kraken after restarting.
- No changes to hardware commands, detector matching or SDK recovery.

## v1.8.23 — RGB recovery and compact dashboard

- Automatic setup retries SDK enumeration briefly without issuing another hardware scan. If an approved combined RAM/GPU scan fails or does not expose all expected controllers, it attempts one recovery of the previously verified subset (or the exact approved GPU-only subset when testing RAM). The unsuccessful additional detectors are disabled in the restored configuration; only a successful recovery qualifies for future automatic startup. A hard system freeze cannot be recovered inside the application, and automatic startup is disabled before an unverified scan.
- The failed initial server log is retained as `openrgb-last-failed-scan.log`, and recovery details are recorded in the Developer console. Malformed individual SDK device descriptors are displayed as unavailable without discarding other valid devices.
- Settings → RGB → Use running OpenRGB connects to an already-running local SDK server on port 6742, without reinstalling or starting a new hardware scan. Stop the managed backend before starting another OpenRGB instance; disable every NZXT detector in the other server. NZXT cooling and lighting remain independent.
- The main page now opens master lighting and device lighting by default, with advanced panels collapsed and cooling telemetry visible. Existing dashboard visibility preferences and all control IDs remain unchanged. Device diagnostic details are now in Settings → RGB → Detected hardware.
- Physical ENE DRAM and combined scan behaviour still require SteamOS testing. This update does not broaden DDR5 detector approvals or modify system permissions.

## v1.8.22 — RAM discovery, GPU effects and grouped dashboard

- Exact V-Color TMXSAL1660830KWK DDR5 kits now match ENE SMBus DRAM when present in the local catalogue, based on a user's successful standalone OpenRGB discovery. Run Settings → RGB → Set up RGB automatically once and approve the proposed scan. Other DDR5 kits and mixed/unknown memory remain excluded from automatic generic detector selection. No physical RAM colour test has been performed by the developer.
- GPU hardware effects (e.g. Rainbow Wave, Runway and Spectrum Cycle) appear when advertised by the SDK. External Control and unknown/configuration modes remain excluded. System-wide lighting still uses solid colours and off.
- Dashboard controls grouped under Lighting, Cooling and Display; hidden groups disappear automatically. Existing visibility preferences remain valid.

## v1.8.21 — Customisable dashboard

- Settings → Dashboard (or Customise dashboard on the main screen): tick or untick any of the ten control panels. Changes are saved automatically in `dashboard.json` in the app's local config directory; demo mode uses a separate file. Show all panels restores the defaults. Hidden panels stay mounted; monitoring, cooling, RGB synchronisation and LCD commands are unchanged. No hidden panel is disabled at the hardware level. Empty lighting columns collapse automatically.
- RAM compatibility remains unresolved for V-Color TMXSAL1660830KWK. No new detector is approved or scanned by this release.

## v1.8.20 — Cleaner Settings and compatibility checks

- Settings has four concise tabs: Hardware, RGB, Display and Diagnostics. Repair, hardware details, manual detector controls and LCD recovery are folded away. Duplicate installation-check and close buttons removed; existing manual recovery actions remain available.
- Last successfully applied master colour, brightness and off state are stored in a separate local JSON file (demo isolated). All off retains the chosen colour and brightness for restoration. On launch the saved values populate the controls; click Apply to all to restore them. Startup does not automatically overwrite individual lighting or cooling settings.
- Hardware inventory is collected before automatic SDK discovery so unavailable device messages use the real identified models. OpenRGB version is queried once per session using no-detection/no-autoconnect options; an unavailable version does not trigger an update or replace the working backend. Explicit ASUS USB mainboard detector names matching the actual vendor/product ID can be recognised from a newer installed catalogue; generic names are not automatically approved.
- ASUS 0b05:1cd2 is recognised as an experimental Hypercolor research lead (different ASUS NEO board, documented logo lighting only; https://hyperb1iss.github.io/hypercolor/hardware/compatibility/). No alternative driver is installed or executed, and no unverified V-Color DDR5 controller is enabled. Additional backend compatibility remains unresolved.
- Existing NZXT cooling, LCD commands and approved OpenRGB scanning safeguards are retained. 195 automated tests pass; Chromium interface checks use simulated hardware. Physical SteamOS verification remains necessary.

## v1.8.19 — Master brightness and lighting availability

- The compact system-wide panel now has a 0–100% brightness slider. Apply to all sends the chosen static RGB colour scaled by brightness to the initialized NZXT hub and compatible, already discovered OpenRGB devices, plus the native Kraken LCD brightness command if initialized. All off also sets LCD brightness to zero; Apply restores the selected brightness and colour. No fan, pump, display mode, image upload or detector changes. RGB brightness is colour scaling, not hardware brightness readback or a dimmer that preserves individual effects/colours.
- Inventory-only RAM and motherboard rows now explain whether an exact detector is missing, needs approval, has a stopped backend, or is approved but not exposed by the SDK. SDK scans log both missing categories. No unverified DDR5 or motherboard bus scans are enabled. Hardware detection and actual output require physical verification.

## v1.8.18 — Guided automatic RGB setup

- First run opens Settings → OpenRGB setup when no devices have been approved. Choose **Set up RGB automatically**. The private backend and SDK are prepared, the isolated catalogue is generated if missing, and GPU, motherboard and memory identity is collected. Administrator RAM identification is requested only when the model is unavailable. Cancel is safe; no live scan occurs during preparation.
- One confirmation lists exact matches, warns before a live scan, and explains any existing detector replacement. The backend recomputes the match list before scanning, refuses altered lists, disables unrelated/NZXT detectors, and remembers automatic startup only after a successful usable scan. Manual tools are under Advanced. Other RGB processes are not killed and system permissions are not silently changed.
- Additional exact motherboard USB IDs: ASUS 0b05:18f3, 0b05:1939 and 0b05:19af, when ASUS board identity and the corresponding catalogue name are present. Source: upstream OpenRGB AsusAuraUSBControllerDetect.cpp commit d8f28b54 (https://gitlab.com/CalcProgrammer1/OpenRGB/-/blob/d8f28b546dbdec5826774852a49a2767ffdff3cb/Controllers/AsusAuraUSBController/AsusAuraUSBControllerDetect.cpp). Exact matches indicate known driver registration, not guaranteed Linux compatibility. More verified model mappings are needed for broad distribution.
- Unsupported hardware (including V-Color TMXSAL1660830KWK) is identified but not scanned using guessed controllers. No automatic SMBus probing or modification of BIOS, firmware, drivers or permissions. No new cooling or lighting command logic.

## v1.8.17 — Compact lighting controls and automatic device listing

- System-wide lighting is a single compact row: colour picker, Apply to all, All off, plus a short status/result. Cooling and LCD are untouched.
- Detected compatible OpenRGB devices, including RAM and motherboard, are automatically included in the device selector and existing global colour operation. Inventory-only entries are shown disabled when no matching device category is exposed; they never become write targets. A sole controllable external device is selected by default.
- Motherboard full model-name and RAM part-number catalogue matches are suggested for review. Generic DDR5/board controllers are not auto-enabled, and existing approvals and NZXT exclusions remain unchanged. There is no verified RGB-controller mapping for V-Color TMXSAL1660830KWK.

## v1.8.16 — System-wide RGB and RAM inventory

- Main screen: Synchronise all RGB applies a solid colour to the initialized selected NZXT hub and compatible, already scanned OpenRGB devices. Turn all RGB off uses Off where available, otherwise black. Unsupported, conflicting or unavailable devices are skipped and the summary and developer console show partial results. It does not scan or start OpenRGB, alter cooling, change LCD graphics, or automatically enable any detector. It is not time-synchronised animation.
- A successful RAM inventory read is cached locally in `~/.config/nzxt-rgb-controller/ram-inventory.json` (or XDG_CONFIG_HOME); refresh after hardware changes. The cache is machine-bound, excludes serial numbers and passwords, and does not authorise scans. Remove the cache file to forget it.
- Motherboard identity and I2C adapter names are collected from sysfs read-only. V-Color TMXSAL1660830KWK is identified as Manta XSky RGB DDR5; no verified lighting controller match is known. Generic ENE/Aura detector names are research leads only. No raw bus scans or permissions changes.
- To automatically start the tested GPU backend, approve only the verified Sapphire detector and tick the existing automatic startup option before the successful manual scan. The scan-loop protection remains active. RAM requires separate confirmation.

## v1.8.15 — RAM identification and lighting diagnostics

Read RAM model (admin) identifies installed memory via SMBIOS only; it does not enable RGB. Review RAM lighting detectors directs you to the RAM candidates. Verify the exact part number and controller against OpenRGB compatibility, add the candidate to the existing GPU approval list, and approve the scan. Do not run the RGB backend as root or enable unrelated detectors. The main dropdown now includes detected non-NZXT SDK devices that are unavailable for lighting, with the reason and advertised modes; Apply remains disabled for those devices. Added Custom, Steady, Constant and Static Color/Colour modes when the SDK actually advertises per-LED or mode-specific colour support. Scan diagnostics report SDK devices, LED counts, raw mode names and colour capabilities, including when no RAM controller was exposed. No kernel drivers or permissions changed. The existing GPU, LCD and cooling paths remain unchanged.

## v1.8.14 — review and approve hardware

Settings → OpenRGB setup now stages exact PCI matches automatically when there is no saved approval; staging is not a hardware scan. Click **Approve selected hardware & start RGB** and review the exact list. Save open work before the first scan: incompatible GPU or SMBus probes may freeze Linux. Optional RAM identification requests administrator authentication for a read-only SMBIOS query; new RAM suggestions are not automatically enabled. Select a verified compatible RAM detector and approve again if necessary. All unrelated detectors and NZXT remain disabled in automatic configuration mode.

Automatic OpenRGB startup is disabled before a new unified scan. Select the optional start-on-launch checkbox to enable it only after a successful scan finds usable devices. Successful automatic configuration records the exact detector list and executable identity; startup invalidates that marker before a scan and recreates it only on success with a usable device. Failed/interrupted scans, changes to the executable or unverified approvals require a new manual test. This avoids automatic scan loops, but is not a guarantee against hardware freezes. Existing manual/advanced mode remains available. Missing approval is reported as an informational setup state, not a failed command. Host inventory is not duplicated in automatic diagnostics. Existing NZXT monitoring, LCD and cooling commands are unchanged.

## v1.8.13 — focused detector matching

Read-only hardware inventory now excludes identified integrated GPUs from GPU detector suggestions, checks model names and gives priority to a verified exact PCI match (1002:7550 / 1da2:3490, Sapphire Radeon RX 9070 XT Pure, OpenRGB MR !2841). Other hardware still requires model verification; this is not a comprehensive PCI database. Settings → OpenRGB setup → **Add exact GPU match** stages the verified name for approval without starting a scan. RAM identification still requires the existing administrator read when SMBIOS is protected. Diagnostics summarize up to 12 unverified candidates instead of printing the entire list. Save work and disable automatic OpenRGB startup before the first GPU scan; Linux RX 9070-series scans have caused system freezes (OpenRGB issue #4888). No detector is enabled without the existing approval workflow. Existing NZXT commands and cooling safeguards are unchanged.

## v1.8.12 — separate Settings window

The main screen now contains everyday lighting, cooling, LCD and fan controls only. Open **Settings** in the header for four pages: **Hardware & startup** (device selection, liquidctl installation, permissions and manual recovery); **OpenRGB setup** (inventory, detectors, installation/repair and backend diagnostics); **LCD & monitoring** (display refresh interval, experimental repair, rotation correction and optional recovery); and **Developer console** (session output, command preview, copy and clear). The Settings window is an in-app modal dialog, not a second controller instance. Close it with Back to controls, Close settings or Escape. Quick links from the system RGB and LCD panels open the relevant page. All inputs and console history remain in the same session; opening or closing Settings does not rescan hardware, repeat startup or stop background monitoring. Expand/minimise all controls applies to the main screen only. The developer console can still be collapsed independently. No changes to hardware commands, startup policy, cooling safeguards, installed configuration or OpenRGB detector approvals in this release.

## v1.8.11 — automatic hardware inventory

On automatic OpenRGB startup and after an approved repair, the program reads PCI display controller IDs, board subsystem vendor/device IDs, RAM SMBIOS manufacturer/part number/size/type, and checks host OpenRGB-named udev rules. It never scans raw I2C/SMBus or enables detectors automatically. The suggested detector menu is a conservative manufacturer/category name match; verify the exact device against OpenRGB's supported hardware list before adding it. Some hardware uses shared controller names, so the shortlist may be empty even for supported hardware.

If RAM information cannot be read normally, click **Read RAM model (admin)** and approve the read in Konsole. Only selected SMBIOS fields are returned (no serial numbers), and no system settings are changed. **Check hardware & permissions** refreshes the local inventory. Host rules presence is not proof that permissions work for every device. No udev rules are installed automatically; see https://openrgb.org/udev for official instructions. NZXT monitoring is independent of inventory operations.

## v1.8.10 — isolated OpenRGB catalogue bootstrap

OpenRGB 1.1 creates its detector catalogue during detection preparation; a no-detect GUI can leave it empty. Startup or Install / repair now attempts catalogue generation with Bubblewrap, in a separate namespace without host USB/I2C devices, sysfs, network or desktop sockets. All generated detector switches are disabled, existing private JSON is backed up and previous approvals cleared. Select only exact compatible RAM/GPU detectors before starting the real backend. Bubblewrap and the AppImage offscreen Qt backend must work on the host; if either fails, no unrestricted bootstrap is attempted. The isolated catalogue is not a hardware compatibility guarantee.

## v1.8.9 — automatic diagnostics and background monitoring

Kraken and other supported NZXT devices still initialize automatically on launch. The local Python server now samples hardware once per second independently of the browser, while the browser displays the latest readings. OpenRGB installation and configuration use the separate existing lock; NZXT write commands still serialize with reads. Manual initialization, refresh and pause controls are moved into a collapsed Advanced recovery section in Setup. Normal coolant restoration no longer pauses monitoring unless explicitly requested. If OpenRGB lacks its detector catalogue, startup attempts to open its private configuration with `--nodetect --noautoconnect`; select supported devices, save and fully close it, then approve detectors through the existing repair workflow. Startup failures automatically add a read-only diagnostic report to Developer console. No unapproved detector scan, privileged repair, firmware change, or fan-curve write is performed. The actual configuration and background GIF persistence require testing on SteamOS.

## v1.8.8 — automatic launch setup

On launch the controller scans and initializes each uniquely selected supported NZXT model once (including the Kraken and fan hub); shared RGB/fan devices are initialized once. It verifies coolant and nonzero pump RPM before enabling Kraken controls. Live monitoring starts at the existing one-second interval, then the independent OpenRGB startup checks the installed bridge, executable and exact saved detector allowlist. It starts/scans only the approved private configuration. First-time installation, changing detectors, permissions, closing external processes and manual repairs still require approval. Auto startup never downloads packages, uploads graphics, restores profiles or sets fan/pump speed. Initialization itself can affect device state; verify cooling and use the startup opt-out if needed. The two startup checkboxes are saved in startup.json. Enable experimental LCD repair once with Remember checked; next launch rechecks the model, firmware 1.1.0 and existing driver compatibility before enabling it. Use original LCD driver clears that approval. Manual scan and initialization remain available. Demo uses separate preferences. Browser monitoring still needs to remain enabled for GIF playback; starting OpenRGB does not pause it.

## v1.8.7 — OpenRGB setup without interrupting Kraken monitoring

OpenRGB operations use a separate lock and no longer pause the browser's live readings. Leave live monitoring enabled (one second) for native GIF playback. This preserves the observed working keep-alive behaviour, without uploading extra graphics or sending new LCD commands. Other NZXT commands still serialize normally. OpenRGB uses only the approved non-NZXT detectors. The executable probe can fall back to headless Qt plugins if xcb fails; actual GUI configuration may still need XWayland. Under Advanced RGB tools, Collect RGB diagnostics reports the detector catalogue, port, PCI display/SMBus devices, I2C node permissions and recent OpenRGB logs without probing hardware. No automatic sudo or permission changes. Real OpenRGB installation and GIF persistence during setup still require hardware verification.

## v1.8.6 — GIF memory and USB verification

A black LCD after acknowledged GIF upload does not establish a decoder fault. The experimental GIF path now validates all sixteen memory records, checks addresses for overlaps/out-of-range values, selects an empty slot and a nonoverlapping gap, checks the actual USB bulk write lengths, and reads back allocation metadata before the display switch. It refuses to wipe or overwrite occupied slots, so repeated tests can eventually run out of space. No automatic memory wipe or firmware changes; no change to static images, coolant restore, fan curves or monitoring. This is a targeted diagnostic/allocator change, not confirmed GIF playback. Try the two-frame test once and copy the Developer console if it fails. If the display is black, reapply a known working static image. If the memory check refuses the upload, do not repeatedly retry.

## v1.8.5 — GIF decoder isolation

The supplied hardware trace confirms successful allocation, transfer-end and display-mode acknowledgements. These are not proof of playback. No additional undocumented USB commands are introduced. With experimental LCD repair enabled, select Animated GIF and tick Low-frame-rate compatibility mode. This is an alternative to existing optimisation: at most 12 complete opaque frames, a single palette, no partial rectangles, minimum 160 ms delays and aspect-ratio-preserving fit. Try `samples/lcd-two-frame-test.gif` first; it should alternate two colours once per second. If it works, try the desired GIF with the same option. If it does not, report whether the LCD remains on the previous graphic, becomes blank, shows a single frame, or reverts to coolant mode. The result is experimental, not a confirmed hardware fix. No change to fan/pump commands, firmware or original liquidctl files.

## v1.8.4 — developer console and LCD diagnostics

- All main control sections can be minimised independently. Expand/minimise all controls from the toolbar; the developer console has its own toggle. The console records a bounded, timestamped session history of manual commands and scans (not repeated live status reads). Copy or clear it at any time. History is in the browser session only; scan summary stays concise.
- Experimental GIF uploads log the prepared payload and HID response headers/status. The existing end-transfer request now waits for the matching acknowledgement before selecting the display bucket. This may address a transfer race; if acknowledgement is missing or rejected, the command fails rather than claiming success. No extra transfer request, firmware change or installed driver replacement. Static-image and cooling paths are unchanged.
- Coolant restore now offers to pause polling (enabled by default on the 2023 Elite). Wait 20 seconds and observe the physical display, then resume manually. This is a recovery attempt, not a guaranteed fix. Enable experimental repair first; send the developer console output if either mode still fails. Do not reinitialize or change cooling curves solely to troubleshoot LCD.

## v1.8.3 — automatic detector configuration

The System RGB panel has an optional automatic configuration switch (on by default). Select exact OpenRGB detector names for hardware you own and have confirmed compatible, then click Install / repair RGB control. The private `OpenRGB.json` is backed up, all listed detectors not explicitly approved are disabled (including NZXT), and only the chosen names are enabled. The approval list is saved in `approved-detectors.json` for future repairs. There is no direct hardware probing during configuration, and no sudo. The list is the OpenRGB software catalogue, not detected hardware. Automatic mode refuses unknown names, NZXT entries, empty selections, and malformed catalogues. It does not guarantee RAM/GPU compatibility or Linux permissions.

If OpenRGB has not generated its detector catalogue yet, setup opens OpenRGB using `--nodetect --noautoconnect --gui`. Open Settings → Supported Devices, save and fully exit (do not scan). Then choose exact names in our application and run repair again. Existing catalogues do not require reopening OpenRGB. Untick automatic configuration to use the earlier manual workflow. Advanced configuration and CLI options remain available. No LCD/cooling driver changes in this release. The real OpenRGB GUI and hardware detection still need testing on SteamOS.

## v1.8.2 — LCD restore, GIF diagnostics and tidy download

- Extract the ZIP. Only the Install and Run desktop launchers and an `Application Files` folder appear in the extracted root. Keep them together. Terminal fallback from the extracted root: `bash "Application Files/install.sh"`, then `~/.local/bin/nzxt-rgb-controller`.
- Enable experimental LCD repair and click **Restore coolant temperature display**. The isolated helper now also handles liquid mode, checking the actual device's mode-switch acknowledgement. It does not change cooling settings. If the display remains stuck, pause live monitoring for about 15 seconds then resume and retry; a similar device has been reported to revert to coolant display when host communication stops. This fallback is not guaranteed.
- GIF optimisation now uses a single shared palette and disables transparency optimisation for a simpler encoding. The experimental GIF path refuses a rejected memory allocation or mode switch and reports the stage. This may help some GIFs but playback is not verified; send Advanced command output and whether the screen remains static, goes blank or returns to coolant if it still fails. Try `Application Files/samples/lcd-test.gif` with optimisation enabled, then disabled if needed. Rotation, static image preparation and existing cooling commands are retained.
- No firmware or original driver changes. Repair remains session-only and is limited to the same hardware/firmware/version as before.

## v1.8.1 — SteamOS Qt and LCD graphics

- OpenRGB starts with a process-local `QT_QPA_PLATFORM=xcb` on desktop sessions with XWayland; headless probes use offscreen if no display is available. No system Qt packages or settings are changed. Configuration failures are logged to `openrgb-configure.log`. A Qt failure no longer triggers an unnecessary AppImage redownload.
- Enable the existing experimental LCD repair, select static image or GIF, choose additional clockwise image rotation, then click Apply display. If the original picture appears 90 degrees clockwise, try 90 degrees anticlockwise (270). This rotates the actual encoded graphic on re-upload, independently of the hardware orientation command.
- Optional GIF optimisation (default when repair enabled) preserves sampled frame delays, reduces to at most 60 sampled frames and 64 colours, and encodes at the actual LCD resolution. Source upload cap 5 MiB; optimiser rejects >300 source frames, excessive decoded pixel counts or >12 MiB encoded output. It does not guarantee firmware acceptance. Untick to try the original encoder. Use the included short `samples/lcd-test.gif` first; `samples/lcd-test.png` tests orientation.
- For OpenRGB, close existing processes if needed, click Install / repair RGB control in Desktop Mode. Save detector configuration with NZXT disabled. For GIF failures, copy the Advanced command output; if accepted but not animated, report what the screen actually shows. Keep firmware 1.1.0 and original liquidctl unchanged. Repair is session-only.

## v1.8.0 — experimental LCD graphics repair

For the Kraken 2023 Elite (broken), liquidctl 1.16.0 on Linux, firmware 1.1.0. The proposed fixes are based on [PR #915](https://github.com/liquidctl/liquidctl/pull/915) and [PR #916](https://github.com/liquidctl/liquidctl/pull/916) by creativeheadz. The helper applies a guarded source transformation in memory, only when uploading static images/GIFs. It refuses unexpected source, versions, firmware and USB IDs; the response handler fails closed instead of accepting a stale reply. No original files or firmware are modified. It does not use sudo, and requires the existing unprivileged device permissions. After scanning and explicitly initializing the Kraken, enable experimental LCD repair, try a small static image then a small GIF. Verify the physical screen and fan/pump readings. Initialization can reset existing settings; reapply your cooling profile if necessary. Disable repair to return to normal uploads; rescan/restart disables it too. The liquid temperature, brightness, fan and monitoring commands are unchanged. Physical testing is still necessary. A circular browser preview is included; this is not a cropping editor. Liquidctl handles upload resizing. No image editing UI is included.

## v1.7.0 — click-to-install and launch, quiet scans, optional OpenRGB cleanup

Extract the entire ZIP in SteamOS Desktop Mode. Double-click **Install System Harbour.desktop** and accept KDE's Trust/Execute prompt if shown. Then double-click **Run System Harbour.desktop**, or select **NZXT RGB Controller** in the KDE application menu. Keep the launchers alongside their companion scripts. If your file manager opens a launcher as text, use the executable `install-click.sh` / `run-click.sh` files (choose Execute), or the unchanged terminal fallback: `bash install.sh`, then `~/.local/bin/nzxt-rgb-controller`. The installer updates only application files and keeps your existing configuration, virtual environments and profiles. The click installer does not automatically download OpenRGB; use **Install / repair RGB control** in the application for that optional backend.

Normal hardware discovery starts on launch and shows a concise success/incomplete summary and device list; it does not check optional Bash aliases until you request diagnostics. Raw commands and output are kept under **Advanced: command output**, collapsed by default, with a Copy button. A successful OpenRGB SDK scan can still find zero usable devices. No lighting or cooling settings are applied by scanning.

In System RGB, tick **Automatically close existing OpenRGB processes before install, repair or start** (off by default, valid for this application session). This explicitly permits closing existing OpenRGB instances before starting a fresh managed backend. **Close all OpenRGB** offers the same cleanup immediately, after confirmation. Unsaved OpenRGB changes may be lost. Only the controller's own backend and verified same-user OpenRGB executables are stopped; external processes receive SIGTERM using Linux PID file descriptors, not a broad kill command or sudo. Unknown programs, other users' processes and unidentified port listeners are not terminated. If a process cannot be closed safely, the application reports failure and asks you to close it manually. Exit controller still stops its own managed server, not unrelated instances. Closing just the browser tab does not stop the controller. Detector approval and NZXT isolation are unchanged; first-time OpenRGB configuration still requires your input. No system-wide installation or permissions changes were added.

## v1.6.0 — one-click RGB installation and repair

In System RGB, select **Install / repair RGB control** and approve. The controller checks the existing bridge and executable, installs missing/broken components in `~/.local/share/nzxt-rgb-controller/`, downloads the official OpenRGB 1.1 x86-64 AppImage from Codeberg if required, verifies the file format and executable, starts the local SDK server and scans. The existing bridge is reused if its import test passes. No sudo, root filesystem changes or raw SMBus scans. The download is HTTPS from the official pinned release URL; no upstream checksum was verified.

On first setup (or if configuration is invalid), the OpenRGB configuration window opens with detection disabled. Disable every NZXT detector and enable only detectors for supported RAM/GPU/motherboard hardware you actually own. Save and fully exit the window including its tray process. The controller automatically continues after it exits. If you take longer than five minutes, finish configuration and click the same repair button again. Live polling pauses while setup is running. The Advanced RGB tools remain available for troubleshooting. Close separately running OpenRGB processes before the one-click action. Existing working NZXT commands remain unchanged. If no external devices are found, model support, USB/I2C permissions or missing kernel access may still need manual attention; do not run OpenRGB as root or enable arbitrary I2C detectors just to fix this.

Automatic download is currently x86-64 only; native compatible OpenRGB installations can still be used. AppImage download, real SDK handshake and actual device access must be tested on SteamOS.

## v1.5.0 integrated RAM/GPU backend (legacy manual workflow)

The controller can now launch and stop its own local OpenRGB server and scan the SDK automatically on startup of that backend. Liquidctl retains ownership of NZXT devices. No OpenRGB binary is bundled, no system packages or kernel modules are automatically installed, and no privileged access is requested. Existing external SDK servers remain supported.

1. Download the stable Linux AppImage for your architecture from https://openrgb.org/releases.html (or use an existing native `openrgb` executable on PATH). Check the exact hardware models against the release's supported devices list. Close other RGB software.
2. In System RGB choose **Install / repair RGB backend**. Confirm in Konsole, then enter the full path to the downloaded official AppImage if prompted. It is copied to `~/.local/share/nzxt-rgb-controller/OpenRGB.AppImage`, and the SDK library is installed in the existing dedicated venv. Internet is needed for pip. Never import an untrusted executable.
3. Select **Configure detectors**. The configuration window is launched with `--nodetect --noautoconnect`, using a private configuration folder. In Settings → Supported Devices disable every NZXT detector and disable unrelated/unsupported hardware detectors. Enable only the supported hardware you actually want controlled. Save and exit OpenRGB completely. Review OpenRGB warnings; do not use experimental or raw SMBus tools.
4. Tick the confirmation box and select **Start backend & scan**. The controller validates the saved NZXT detector entries and launches OpenRGB on localhost:6742 with no GUI requested. After startup it scans the SDK. If detection is still running, select Scan existing server again. Choose the RAM or GPU, a supported mode and colour, then Apply selected lighting. No automatic lighting writes on scan.
5. On later launches, select Start backend & scan (approval required each session); no separate OpenRGB window or manual SDK start is necessary. The controller stops only the server it launched when Quit is used or the terminal exits normally. Stop managed backend also works explicitly; killing the controller abruptly may leave a server running. Closing the browser alone does not quit the local controller. A separately started server is never stopped by the app.

Managed server logs: `~/.local/share/nzxt-rgb-controller/openrgb-server.log`. Private configuration: `~/.local/share/nzxt-rgb-controller/openrgb-config/`. If the OpenRGB version lacks localhost binding flags, or the saved detector format cannot be verified, managed startup is blocked; configure a compatible OpenRGB local server manually instead. OpenRGB may need FUSE to launch an AppImage, and Linux permissions/I2C drivers to discover hardware; see https://openrgb.org/udev and https://wiki.archlinux.org/title/OpenRGB. The app never enables raw I2C access or bypasses these safeguards. RAM/GPU support and actual hardware writes are unverified here. A successful SDK command is not a physical LED readback.

## v1.4.2 responsive interface and SDK diagnostics

Hardware commands are still serialized; ordinary editing inputs, fan curve sliders and the pause control remain available while a command runs. Disabled command buttons use a normal unavailable cursor instead of a wait cursor. Routine commands no longer rebuild the NZXT device dropdowns or automatically scroll the page. Live monitoring defaults to one second, with two- and five-second options; pending hardware commands take priority over new polling reads. A read already in progress must finish. Pausing retains last readings, explicitly labelled paused.

Check SDK connection tests the bridge import and localhost TCP port, without lighting changes. Scan verifies the SDK protocol and inventory. Connection refused means start the separate OpenRGB server with NZXT detectors disabled. The bridge does not install or launch OpenRGB. Keep the SDK server bound to localhost.

## v1.4.1 cooling and LCD improvements

Quiet mode: 30% through 28°C, 40% at 32°C, 55% at 35°C, 80% at 40°C and 100% at 45°C. Custom mode allows three editable points (20–28, 29–33, 34–39°C) with non-decreasing 30–100% duty; the curve retains at least 80% at 40°C and 100% at 45°C. These are requested duty values, not RPM targets. Both modes require explicit supervised testing confirmation and valid coolant/pump readings before applying. Missing/zero fan RPM on immediate low-speed readback attempts full-speed fallback. This is not continuous safety enforcement; watch actual fan RPM, CPU and coolant temperatures under load and verify settings persist. The pump is not adjusted by these modes. Zero RPM remains separate and opt-in. Custom points are session-only.

The 2023 Elite `(broken)` label is from liquidctl, not a hardware fault diagnosis. LCD command success means the process returned zero, not that the physical screen changed. An optional +90° correction sends `(desired - 90) mod 360` only on that exact model if you observe that offset; do not enable it otherwise. GIF/static image problems remain driver/firmware dependent. No firmware or driver patches are installed. See https://github.com/liquidctl/liquidctl/issues/631 and https://github.com/liquidctl/liquidctl/issues/925.

## v1.4.0 optional system-wide RGB

Existing liquidctl support and one-second monitoring are unchanged. Use the new System RGB panel for devices already discovered by an OpenRGB SDK server. It does not automatically probe SMBus, install kernel drivers, or change permissions. Setup:

1. Download a stable OpenRGB release from https://openrgb.org/releases.html (AppImage or your preferred supported Linux installation). Check your exact hardware in the official supported devices list, https://openrgb.org/devices_pipeline.html. Set up permissions following https://openrgb.org/udev.html if needed. RAM and some GPUs require working I2C/SMBus access; do not force raw bus scans or enable unsafe experimental detectors.
2. In OpenRGB settings disable NZXT device detectors (including Kraken, RGB hubs and Smart Device) and restart OpenRGB. Close other lighting programs. Avoid concurrent hardware ownership. OpenRGB itself may probe hardware at launch; review the detectors and warnings before scanning.
3. In OpenRGB's SDK Server tab bind to localhost (127.0.0.1), port 6742, and start the server. Keep it running. Do not expose the SDK server to the network.
4. In this controller click Install / repair SDK bridge and approve the terminal prompt. This installs openrgb-python into a dedicated user venv, requires internet, and does not install OpenRGB itself. Alternatively run bash ~/.local/share/nzxt-rgb-controller/openrgb_setup.sh.
5. Click Scan other RGB devices; select a detected device and a supported lighting mode. Static/direct/solid/fixed or breathing with a color, and native Off are offered only if reported by the device. Use a black color for devices with no native Off if supported. No automatic write or saved profile for external devices yet. Duplicate identities and NZXT devices are excluded; if the SDK lists an NZXT device, all external writes are blocked until it is removed. Rescan after changing devices. Commands use the same fresh SDK connection for identity checking and writing. SDK completion does not prove LEDs actually changed.

Demo mode simulates RAM and GPU without SDK or hardware. Hardware and real SDK testing remain necessary. If a device is missing from OpenRGB, this controller cannot control it. The existing NZXT hub remains independent of the optional bridge.

## v1.3.2 live monitoring

Automatically requests coolant temperature, pump RPM, radiator fan RPM and compatible case fan hub RPM once per second while the interface is open. Actual refresh speed depends on liquidctl response time, browser scheduling and USB access. Monitoring uses status commands only, pauses while control commands run, and never queues overlapping reads. Failed or missing readings are shown as unavailable, not zero. Use Pause live updates to stop polling. The RGB-only controller does not report fan RPM; motherboard fan headers are not monitored.

## v1.3.1 fix

Recognises `Result #0:` from filtered liquidctl lists as well as `Device #0:` and `Device ID 0:`. Exact model and single-result checks remain in place. Close the running app before upgrading; reinstall using the same installer. Existing profiles remain intact.

## Install

Extract the ZIP, open Konsole in this folder and run `bash install.sh`. Launch from the application menu or `~/.local/bin/nzxt-rgb-controller`. Install files live in your home directory. The installer does not download anything or change the system partition. The application launches a local browser interface; leave its terminal running. `--demo` simulates three devices without changing hardware or shell files. `--no-browser` prints the local URL. The application is intended for Desktop Mode; Gaming Mode has not been tested.

## Setup & Hardware

The application checks liquidctl and scans at startup. It searches the application-managed venv, `~/liquidctl-env/bin/liquidctl`, `~/.local/bin/liquidctl` and PATH; each candidate must pass `--version`. It runs `liquidctl list`, checks NZXT status commands, and displays detected models, supported functions and errors. It also inventories USB devices with NZXT vendor ID 1e71 when Linux sysfs is available. USB inventory is not proof that liquidctl supports a device. No lighting or cooling settings are applied during detection. Choose a device for each role; if only one compatible device is detected it is selected automatically. Identical/ambiguous model matches are blocked, not controlled together. Rescan after connecting/disconnecting devices. A rescan resets software initialization state (not hardware). Status success alone is not evidence that every write command is supported; initialize and test each feature under supervision.

### Repair buttons

- **Install / repair liquidctl:** opens Konsole; when accepted creates a Python venv in `~/.local/share/nzxt-rgb-controller/venv` and installs liquidctl from PyPI. Requires internet, working Python venv/pip and any OS libraries needed by liquidctl. Does not alter existing `~/liquidctl-env`. If a working binary exists it is left alone.
- **Update liquidctl:** with confirmation installs/upgrades the managed venv, which takes precedence during future scans. Existing installations remain intact. The latest package is not automatically installed without your approval.
- **Repair aliases:** with confirmation backs up `.bashrc` and appends definitions for `nzxt-rgb` and `nzxt-kraken` using the selected executable and model names (or your generic match strings). Earlier definitions are preserved, with the appended aliases taking precedence in normal Bash startup. Fresh Bash or `source ~/.bashrc` is needed. Aliases retain your original `sudo` pattern; the app itself normally runs liquidctl without sudo. Aliases are optional. If multiple devices match, use the app's selector rather than broad shell aliases. Review the file and remove appended definitions or restore the backup if needed.
- **Enable device permissions:** opens Konsole and explains the change, downloads the upstream liquidctl udev rules from the official GitHub repository for review, and requests separate approval before copying to `/etc/udev/rules.d/71-liquidctl.rules` with sudo. Existing local rules are never overwritten. These rules cover all supported liquidctl devices, not only NZXT. No passwordless sudo, no changes to sudoers, no SteamOS read-only disabling. Reboot after installing the rules, then scan again. To undo a newly installed rule, remove that exact file with sudo, reload udev rules and reboot. Do not remove a pre-existing rule. Internet, curl, sudo, and a working udev installation are required. If your system blocks the change, the terminal shows the failure. Do not disconnect a running AIO pump.

After any repair, return to the application and run Check installation & aliases again. It does not assume the terminal repair succeeded. Diagnostic results include raw CLI output; failed alias checks do not block the direct application backend. The aliases are inspected, not executed verbatim. The application checks the underlying `liquidctl` version, list and status commands instead. Prefer unprivileged udev access; advanced users who already intentionally use sudo with liquidctl can launch `~/.local/bin/nzxt-rgb-controller --sudo-fallback` from an interactive Konsole and authenticate. This uses non-interactive sudo for subsequent commands and may fail when credentials expire or sudo policy is incompatible. No passwords are collected by the application. A user-writable venv run as root has security implications; direct device access is preferred.

## Model capabilities (conservative allowlist)

- NZXT 2023 RGB Controller / NZXT RGB Controller: sync and 3 RGB ports, no fan speed.
- Original NZXT RGB & Fan Controller / Smart Device V2: sync and 2 RGB ports, fan1–fan3.
- NZXT RGB & Fan Controller (3+6 channels): fan speeds only; upstream currently documents no RGB control.
- HUE 2: 4 lighting channels; HUE 2 Ambient: 2. No fan speed.
- Kraken Elite, supported Kraken 2023 / 2024 Plus and Z3 model descriptions: existing cooling and LCD controls, subject to firmware and driver support. Other models appear in inventory but controls are disabled. Kraken pump RGB ring is not supported by the existing liquidctl driver; no ring commands sent.
- Unknown models: detected only. Models not recognized by liquidctl can appear in the USB inventory. Different liquidctl releases may label hardware differently. Report the diagnostic output for additional support.

See upstream documentation: https://github.com/liquidctl/liquidctl/blob/main/docs/nzxt-hue2-guide.md and https://github.com/liquidctl/liquidctl/blob/main/docs/kraken-x3-z3-guide.md .

## RGB, fan control and LCD

Select an RGB device and choose fixed, off, fading, breathing, super-breathing, marquee, candle or rainbow wave. Effects depend on connected accessories. Lighting profiles are saved per model; older v1.2 unscoped profile.json is left intact rather than automatically applying it to a new device. Never assume a previous profile is appropriate for replacement hardware. Explicit Restore is required. When one device handles lighting and fan speed, initializing either panel may reset device settings; verify both afterwards.

Kraken cooling supports always-running fan curves, full speed and optional zero RPM. Only enable zero RPM after confirming fans are connected to the Kraken, support stopping and restart reliably under supervision. A 25–30°C adjustable stop threshold, 40–100% restart duty, 80% minimum duty at 40°C, and 100% at 45°C are sent to the cooler. Pump speed is not modified. The app checks coolant and pump telemetry before allowing stop mode and attempts full-speed fallback on unsafe readings immediately after setting a curve. It is not a continuous watchdog; firmware may clamp zero RPM or fail to persist settings, and actual RPM must be verified. If the fan wiring is to the motherboard, use the BIOS or supported motherboard controls instead. The case fan panel requires explicit confirmation that these channels are case fans, not pumps or radiator fans. It uses fixed 40–100% duty only. Do not use multiple control utilities simultaneously.

LCD: coolant temperature, PNG/JPEG images, GIF (firmware dependent), brightness and orientation; upload limit 5 MiB. The driver controls the actual display. Readings are updated automatically; graphs are not historical.

## Testing and limitations

From the development files, `python3 -m unittest -q` runs regression and simulated discovery, device selection, permissions failure, duplicate-device safeguards, cooling, alias repair and HTTP API tests. Hardware/SteamOS GUI testing is still necessary. Internet package installation and real privileged udev changes have not been executed in the development environment. Unknown models are intentionally blocked, and multiple identical hubs cannot yet be individually selected by serial number. The application is Linux-oriented, not a Windows release. No background automatic restoration or persistent fan control service is installed.

### GPU fan settings
Select a curve preset, then confirm and apply. Zero RPM is a separate verified firmware setting; unsupported hardware is disabled. Test fan response at idle.

### Quick view

Open Quick view in Profiles. Choose a saved profile for dashboard review, filter the list with the optional on-screen keyboard or open a saved design in the lighting and display editors. Adjust each brightness separately. Choose Apply in the full controls when you are ready and have checked the device. Enabling automatic switching is a separate confirmed preference. It uses existing lighting and screen permissions. Cooling stays unchanged.

The Health tab shows recent readings, up to an hour of observed peaks and the first health notices. A dash means no usable reading. Use Page Up and Page Down to change tabs. With a standard controller, use the shoulders for tabs, up and down for focus, left and right to adjust, A to select and B to go back. Availability depends on Steam Input and the window. Decky is optional and no companion is bundled.
