## v2.0.0-beta.2 · supervised checks still required

### Saved profile window

In a disposable demo with simulated cooling, open Profiles and apply a saved profile with cooling selected. Cancel the confirmation and check that navigation works. Repeat, confirm and let the countdown finish. The progress window must be visible over Profiles. Check Stop remaining steps while a simulated command is pending. Close must stay unavailable until completion. Close the results, switch to Cooling and repeat with Escape. Check keyboard focus and small screens. Repeat with a lighting-only profile, which should skip the cooling window.

Use an idle machine. Obtain the operator’s agreement before each visible change. Review target, expected output, countdown, cancellation and recovery first. Never alter a busy or remotely unattended cooling system.

1. Back up profiles, record startup choices, end sessions and verify factory cooling. Check a clean Desktop Mode installation, the in-app upgrade, native window, administrator cancellation and optional helper repair.
2. Check the selected NZXT port, each memory module and GPU light separately at 0%, a low level and full brightness. Confirm siblings stay unchanged. Test Cancel, Stop, timed restoration, Off, saving, restart and a disconnected target.
3. Check both assigned games, overlap, exit, a crash, the tray and return to the desktop. Observe the real Kraken screen at every step. Repeat after cold boot, sleep, resume and a Gaming Mode transition. Verify both memory modules and a deliberate OpenRGB stop.
4. Measure idle, minimised and gaming overhead with factory cooling active. Check CPU, GPU, coolant and fan readings. Separately supervise each approved idle-only fan test and independently confirm factory recovery before further use. Record failures and unsupported devices.
5. Exercise backup import, rollback and removal on a disposable installation. Review helper revocation and retained files. Use DEVELOPMENT.md in the source repository for the master record.

## Earlier results

## v1.9.0-beta.39 — release checklist

This beta separates command acceptance from physical verification. Automated checks used fixtures, temporary installations and a demo controller. Use supervised testing on each target machine before relying on physical behaviour.

| Items | Work checked in this build | Still to verify |
|---|---|---|
| 01–04 | Opt-in brightness follows each saved display, including zero. A 12-switch replay requested 100% six times and 0% six times. With the option off there were no automatic LCD commands. Missing and mismatched devices were skipped. | Check the illuminated screen on the target Kraken. |
| 05–09 | Two bounded retries, two-sample detection, rapid target changes, independent RGB failures, accepted-command status, dashboard draft protection and tray hints. | Observe a busy device, screen preview and native tray together. |
| 10–12 | Separate brightness and mode controls, saved coolant and verified GIF reuse, no automatic uploads, resume simulation, editor previews and independent inclusion settings. | Test a verified graphic, device reconnect and sleep on SteamOS. |
| 13–16 | Driver restart guidance, watchdog and recovery fixtures, missing readings, priority warnings and manual OpenRGB stop. Simulated reconnect preserved Off and rejected incomplete RAM verification. | Check both DIMMs after a cold boot and resume. Keep GPU tests supervised and idle only. |
| 17 | Thirty session events and a copyable report with numbered profiles and fixed result labels. | Verify clipboard behaviour in the native desktop window. |
| 18–19 | Legacy updater, offline and incomplete release handling, archive checks, compatible snapshot chooser and failed demo startup recovery. | Retain a manual installer for power loss or a native launch failure. |
| 20–21 | Keyboard, narrow viewport, status and performance counters. A six-second demo sample per phase recorded six monitor attempts at idle, without UI polling and through repeated switches. | Measure physical USB activity, full desktop resource use, minimised behaviour and real gameplay. |
| 22–24 | 901 automated tests passed. Temporary clean install, beta.38 upgrade, profile and graphic retention, backup, restore, rollback and uninstall checked. | Native AM5 and AM4 runs remain open. |
| 25–26 | GitHub digest, unique package, fixed paths, syntax and version checks. Updated privacy, credits, compatibility and changelog. | Independent publisher signing, project licence and stable release review. |
| 27–28 | Quick view uses existing readings. Keyboard selection opens the dashboard for review. The one-minute idle check can be cancelled and leaves fans unchanged. | Native controller navigation, Gaming Mode transitions and active fan calibration are unverified. No new fan writes enabled. |
| 29–32 | Workload comparisons, optional local 7/30/90-day history, separate storage history, read-only RPM and duty reporting, update channels and opt-in checks. | Compare long-term readings and newly recognised sensors on real hardware. |

### Native acceptance run

1. Back up settings and keep a working installer. Check normal cooling, devices and both RAM modules before enabling automation.
2. Configure desktop and game profiles with different display brightness. Enable **Follow profile brightness** alone. Launch and close two games three times each. Wait for two detection samples at every change. Compare **Recent profile switches** with the screen. Verify that cooling and saved graphics stay unchanged.
3. Repeat a fast game restart, overlap, sleep and resume. Check a manual display edit, screen-only retry and an intentional OpenRGB stop. Check the tray and Quick view using the target display scale.
4. Check the app in Desktop Mode and Gaming Mode where available. Record unavailable combinations separately. Keep experimental GPU tests at idle, close competing controllers and check factory cooling after any stop.
5. With the app idle, test update discovery, confirmation and restart. Check saved profiles and permissions. Revoke permanent GPU authorisation before a supervised rollback. Keep the previous ZIP until native launch succeeds.

## v1.9.0-beta.38 — in-app updates and contextual recommendations

Use an isolated installation to test **Settings → Updates** with a newer release fixture, no update, an offline connection, an altered ZIP and an older build. Confirm checking and downloading leave the running installation alone. Exercise active cooling and overlapping operations using fixtures. Confirm they prevent installation. Check the restart, saved rollback snapshot, retained profiles and disabled automatic GPU start after updating. Verify the SteamOS desktop window and tray separately.

1. Use fixtures for elevated temperatures, a stopped pump and missing RAM access on a supported kit. Confirm urgent cooling advice appears ahead of setup tips in **Overview** and **System health**. Restore the readings and check that the advice updates. Never interrupt real cooling to reproduce a fault.
2. With no editable AMD fan curve, compare a saved option newer than the current boot with one that predates it. With OverDrive disabled, only the newer option should prompt a restart. Check unreadable settings, conflicting options and a non-AMD card separately. Confirm the app avoids a definite restart recommendation in those cases.
3. Compare an untouched GPU profile, an active supervised profile, stale telemetry and a completed stop or reset. Check that factory cooling is never inferred from fan speed alone. Repeat with Zero RPM enabled and switch the selected GPU to check which card the advice describes.
4. Pause live readings and inspect the cooler guidance, then resume. Use fixtures for incomplete RAM detection, a missing SMART utility and a drive with denied SMART access. Confirm the advice fits the reported condition and viewing it starts no repair, hardware test or administrator prompt.

## v1.9.0-beta.37 — RAM access and detection

1. On the matched SteamOS system, save your work and note the current lighting profile, detected modules and GPU. With RAM access missing, check that startup and diagnostics leave permissions unchanged. In **Settings → Lighting → Automatic RGB setup**, cancel **Repair RAM RGB** at the desktop prompt and verify that no scan starts.
2. Approve the repair and check that access changes only on the matched motherboard adapter. Confirm that the app checks access before the live scan and respects scan cancellation. Approve the scan and verify that OpenRGB lists both modules and the GPU. Confirm that a saved **Off** profile stays **Off**. Check each module's LEDs separately with an intentional colour change, then restore the original settings.
3. Test **Set up RGB automatically** with the same missing permission. With both modules already working and no persistent rule, test **Keep RAM access after restart** and check that it does not start another scan. Restart SteamOS and confirm the active desktop session can still reach the correct adapter.
4. Choose **Remove RAM access** and restart. Confirm the app's rule is gone, unrelated rules are intact and permissions reflect any remaining system policy. Test missing, ambiguous or changed adapters, mixed RAM kits and unavailable desktop authentication using fixtures. No permission change should occur for an unverified target.

## v1.9.0-beta.35 — competing GPU software
With factory cooling verified and the GPU idle, launch LACT's service. Open System Harbour and confirm it reports LACT. Tick Allow automatic LACT service stop and Remember my authorisation selections; verify that the advice immediately acknowledges the permission, but the daemon is not stopped merely by ticking. Use the existing supervised Apply/Start GPU cooling path, and, separately, a previously qualified automatic GPU startup. Confirm the actual service is stopped only when needed and System Health clears after detection. Close the LACT application if it is still reported. Untick permission and verify takeover is refused. Test another competing tool, GUI-only LACT, active existing cooling, busy GPU and skipped startup. The root worker, authorisation and idle watchdog are unchanged. Stop custom cooling, verify physical factory cooling, and manually restart LACT if desired; boot enablement remains unchanged.

## v1.9.0-beta.34 — optional GPU safety advisories
In Settings → Cooling → Cooling watchdog, confirm the safety advisory checkbox starts enabled. Disable it and verify Overview and new notifications no longer include GPU temperature/competing-software advisories (historical observations remain). Open System Health and confirm GPU diagnostics and other alerts still appear. Re-enable and confirm automatic checks resume; quit including tray, relaunch and check the saved setting. If a supported GPU or background session is absent, verify adaptive controls/recovery; confirm background failure notices and mandatory watchdog behaviour remain regardless of the toggle. Keep custom cooling idle-only; these checks do not establish physical or gaming-load safety.
 
## v1.9.0-beta.33 — qualified GPU auto-start
Use the real supported AMD GPU with permanent authorisation ready, a saved startup profile including GPU, editable curve with Zero RPM off, and saved GPU/background/admin approvals. Keep the machine idle. Fully open System Harbour so both GPU and master editor values load. Manually start background cooling, wait for fresh verified matching response and physically verify the fans. In Settings → General → Startup profile, enable verified GPU auto-start. Stop the background service and verify factory recovery, then fully quit and manually reopen. Confirm the service starts once without a password prompt, verifies response and reports actual live status. Stop the service and verify factory recovery before starting games. Confirm disabled, demo, login/hidden, changed curve/profile/kernel, missing fan/temperature/load telemetry, unknown service status, conflicting LACT, and high load skip automatic launch. Test an existing background service is not restarted, disabling leaves a running service alone, backup restore disables autostart. Never test this under gaming load. The build environment cannot establish physical response or native SteamOS launch behaviour.

## v1.9.0-beta.32 — GPU startup editor
In Settings → Profiles save two different master GPU cooling presets with distinct supported minimum duties. Select one in General → Startup; fully quit including the tray and launch. Confirm both cooling panels, GPU curve and duty slider reflect the profile once the GPU is detected. Repeat with an explicitly saved compatible individual GPU draft, delayed GPU detection, an excluded group, an incompatible draft, Zero RPM-supported/unsupported drivers and Maximum cooling. Verify a later poll does not overwrite your edited draft. No automatic fan writes or background GPU service start; live fan state remains separate. Physically verify cooling before supervised tests.

## v1.9.0-beta.31 — startup profile
Save two different profiles. In Settings → General → Startup choose one for the next launch, then fully exit (including tray) and relaunch. Verify chosen profile, RGB commands and dashboard cooling selections; repeat with automatic switching enabled while no assigned game is running. Launch an assigned game, exit it and verify the configured desktop profile returns. Test disabled/missing startup preference, slow/failed OpenRGB startup, repeated refresh and persistence after reboot. No automatic fan/profile display writes; verify hardware before applying cooling manually.

## v1.9.0-beta.30 — profile/dashboard verification
Create two profiles with distinct cooling presets, floors, RGB colours/effects/brightness and an off profile. Change master and individual selections using the custom dropdowns, verify autosave, select/apply each profile, and compare dashboard settings and graphs to the profile. Verify supported commands update individual panels, failed/skipped devices are unchanged, absent hardware preferences are preserved, automatic switching loads the master dashboard without applying fans, and later GPU discovery restores the selected master floor. Repeat after restart. Use supervised idle cooling only.

## v1.9.0-beta.29 — graphical setup
Verify factory GPU cooling, stop all tests, open Settings → Authorisation, and test Install, Repair / update and Revoke separately. Cancel the graphical password prompt and confirm no automatic retry. Verify no action in demo mode, buttons disabled during a GPU operation, unsupported hardware cannot install from the GUI, and manual fallback remains available. Test with no graphical authentication agent. Check installed state after each action and reboot. The build environment cannot activate the live service or test physical GPU cooling.

## v1.9.0-beta.28 — permanent GPU authorisation

On a test machine, confirm factory cooling, install the app, exit it, and install the optional system service as documented. Verify root-owned helper/unit files, account-only socket access and rejection of another UID. Confirm the UI shows ready, then test unlock, supervised idle cooling, recovery, background start/stop, app restart and reboot without password prompts. Revoke and confirm ordinary prompts return. Verify unsupported, missing or mismatched helpers report unavailable without automatic elevation. Do not use experimental cooling under gaming loads. Native testing remains pending.

## v1.9.0-beta.27 — GPU approval

- With factory cooling verified, tick Remember administrator approval and unlock GPU cooling in Settings. Confirm a single OS prompt, then check status and reopen Settings without a second prompt. Test lock and relaunch. No fan commands are issued by unlock. Native polkit behaviour requires SteamOS testing.

## v1.9.0-beta.26 — profiles and dashboard autosave

1. Select or create two profiles. Change the system colour and master cooling preset in one; verify the saved profile name appears and switch back and forth. Close/reopen and verify the values persist. Saving must not issue fan commands.
2. Change a supported master fan floor and confirm other device settings remain intact. Verify absent device settings survive. Try individual draft edits and verify manual profile selection reloads those drafts; check that no device commands run on selection.
3. Apply a compatible Kraken image or brightness manually and check saved profile display details.
4. Enable automatic game switching and assign different cooling presets to desktop and game profiles. With factory cooling verified and no supervised test active, launch/close the game; verify RGB and cooling selection/status. Real fans must remain unchanged by automatic switching. Do not run an idle-only GPU test under gaming load.
5. Report failures, device models and diagnostic report; physical unattended cooling validation is still outstanding.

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

# System Harbour 1.9.0-beta.14 — local beta candidate

This is not a public release or a claim of compatibility with untested hardware. Keep a known-working archive and back up settings before upgrading. Existing configuration paths remain unchanged. The application works offline; no automatic uploads or remote update source are configured.

## Test matrix
- Storage: launch and confirm a silent snapshot, correct device identity, source and cache age. If SMART is unavailable, verify the explicit administrator check and history. No prompt should appear on launch. Verify capacity and clearing local history.
- Dashboard temperature lighting: select Temperature effect in the normal RGB effect dropdown; verify individual scope, system-wide target selection, and return to native effects, save/load a profile, test dark dropdowns and manual start. LCD: test custom two-sensor preview, static upload and missing telemetry.
- Demo mode: test UI, profiles, schedule (including midnight), static LCD preview, simulated missing sensors, mixed coolers, fan stalls, and disconnections. Demo writes must remain in demo configuration.
- Real hardware: test detection, manual lighting, static LCD playback, a 15-minute supervised temperature lighting session, schedule and tray chooser. Check that manual lighting/profile operations stop temperature lighting. Verify that unsupported hardware is hidden and saved configurations remain intact.
- Custom temperature rules: configure two different devices and sources, test custom stops and blended colours, save to a profile, restart, load and start manually. Confirm missing devices prevent start, unselected lighting stays unchanged, and manual profile changes stop the session. Report physical behaviour before continuous or automatic temperature lighting is enabled.
- Cooling: factory cooling for gaming baselines. Existing experimental idle watchdog limits remain unchanged. No unattended custom cooling, automatic fan/pump changes or new cooler writes.
- Record actual device, firmware, driver and distribution details; export compatibility reports locally and review before sharing. Physical verification is required per feature.
- Public distribution gate: native SteamOS and other distribution testing, licence review, dependency provenance, independent security review, reproducible performance checks, signed update mechanism and a trusted release location remain outstanding.

## Beta.18 release checks still required on physical systems
- Compare backend and entire application process-tree CPU/RAM at startup, idle, tray and gaming; record hardware, SteamOS version and renderer. Do not infer actual performance improvement from unit tests.
- Test Qt tray notifications with real warnings already present (do not induce unsafe heat), no repeat spam, pause/resume and browser fallback; ensure the four-per-page overview still works.
- Test large local backup restore, previous backup retention and manual profile application; check that automation and approvals do not become enabled by import.
- Test limited diagnostic export and review fields before sharing. Simulate absent hardware and permission failures without enabling any new hardware controls. Test actual disconnect/reconnect only when factory cooling is verified and the system is idle; do not unplug essential cooling equipment while powered.
- Close background cooling and thermal lighting, restore/verify factory cooling, then exit the tray before repair or rollback. Keep configuration and a known-good archive. Full uninstaller and signed remote updates are not shipped in this release. Revert optional OS/driver changes explicitly through the existing recovery workflows before any manual removal.
- Run external compatibility, accessibility, independent security and licence review before publishing. Do not extend supervised cooling leases until hardware-specific tests establish safety.

## 2.0 pre-release observation sheet

Use one row per feature, endpoint and run. Keep a private log with build, model and board revision, OS, firmware, driver, action approved, expected change, observed output, recovery evidence, result and limitations. Share only sanitised fields. Mark a missing device or denied operation explicitly. Keep a known-good installer and independent configuration backup. Obtain operator agreement for **each** change and keep factory cooling for games. Never disconnect essential cooling while powered.

1. **B45** Inspect the selected driver, dependency methods and previous selection. Start at an idle desktop, record pump, coolant and fan readings. Test every NZXT port, each of two DIMMs on the exact matched adapter and GPU light individually at zero, low and full brightness. Check sibling outputs, reboot retention, saved Off, manual OpenRGB stop and approved reconnection. Repeat the Kraken checks with brightness alone, coolant, an approved still upload and a previously verified GIF slot. Verify duplicate suppression and one screen-only retry by observation. Check countdown cancellation, early stop, timer, superseding edits and a simulated restore failure.
2. **B46** Separately check cancellation, install, activation, persistence, repair and removal of GPU authorisation. Match physical wiring and idle telemetry to the reviewed target, speed, duration and group selection before each supervised test. Verify stop, expiry and factory recovery through current driver state, fresh temperatures, fan response and physical inspection. A reset request or RPM alone is insufficient. Stop at stale or disappearing readings, unexpected heating or uncertain control. Avoid load pending independent recovery. Use fixtures for forced failure, sensor loss, competition, service interruption and shutdown. Do not stage unsafe live faults.
3. **Board mapping** For each NCT6798/6799 board revision and BIOS, use its manual and powered-off wiring inspection. Record CPU, CPU optional, chassis, radiator and pump headers separately. Compare labels, fan indices, RPM, control policy and PWM/DC signal readings. Leave unknowns unassigned. A matching driver name does not establish a physical map. No board mapping has been qualified for writes.
4. **B47** Repeat on AM5 and available AM4. Compare two assigned games, overlap and exit/crash, launcher persistence, tray, manual hold and desktop return. Check a cold boot and approved suspend/resume separately. Observe native installation, restart, backup, recovery and removal on a disposable setup. Exercise keyboard, controller, screen reader, scaling, narrow/wide and multiple displays, and both Gaming Mode transitions.
5. Repeat at least three comparable starts and fixed-duration windows per build and workload. Record elapsed startup to usable readings, summed process-tree CPU as a percentage of one logical CPU, simultaneous proportional memory (PSS, including renderer), peak and growth, sensor interval and USB activity. Compare game runs with the app off and on using the same scene, settings and factory cooling. Record average FPS, frame-time distribution and duration. Report missing counters, crashes, incorrect targets, configuration changes and recovery during a 24–72 hour soak. Never infer gaming overhead from the demo benchmark.

### First launch, optional components and removal

During the read-only review, check that unavailable GPU inventory and failed service status are reported as unknown. A failure to verify LACT on a systemd host must prevent a new GPU cooling request, including one with automatic service stop selected. A detected competing controller still prevents a reset. Simulate failures in fixtures only. Never disable a service, obstruct a sensor or interrupt active cooling to manufacture a failure.

Use a disposable SteamOS account or a dedicated test machine. Take a private backup before changing a real installation. Record a result for each row. Hardware detection, administrator approval, restart and any visible change each require the operator's agreement. Skip the affected row if the operator is unavailable.

| Scenario | What to check |
| --- | --- |
| Fresh, offline and without hardware | Walk through all eleven screens. Use Back, Escape and reopen. Skip optional setup. Confirm the summary matches the selected options, a profile can be saved locally and the user can reach the dashboard without a driver. Check that cancelling first run does not enable automatic device startup. |
| Existing installation | Preserve its choices, graphics, assignments, selected driver, storage opt-out and login settings. Review defaults without applying them. Confirm a private recovery copy exists before changing settings. Compare the result after a full exit and relaunch. |
| Competing edits | Change a profile, dashboard layout or reviewed startup option from a second window. Check stale saves are refused where applicable. Generate a second, changed diagnostic report before saving the first. The first window must request a new review. |
| Cancellation or offline failure | Stop tests, verify factory cooling and pause switching before changing a driver. Cancel preparation during download and before selection. Check that the current driver is still selected. Confirm a later attempt is independent. Repeat with no connection. |
| Optional permissions | Decline each prompt separately. Verify no new privilege is assumed or reported. Confirm a denied component leaves other monitoring usable. Record grant, revocation and restart behaviour separately for each approved component. |
| Recovery and removal | Review a compatible backup, cancellation and a rejected incompatible rollback. Check a staged restore on the next launch. Exit the tray and revoke permanent GPU authorisation before removal. Cancel the graphical removal once. On a disposable installation, complete it and compare retained files before and after reinstall. |

### Accessibility, window changes and screenshots

1. Start with a keyboard and a clean demo profile. Check tab order, active focus, Escape, Back and focus return after each dialog. Operate selectors, named numeric inputs, curve points and reorder controls without dragging. Listen to warning, error and progress announcements with a native screen reader. Check accessible names, units and values against the visible controls. A focused Stop action must remain reachable.
2. Repeat with large text, zoom and fractional scaling, a narrow window, 1280 × 800 and a larger external monitor. Move between displays and back. Check scrolling, chart alternatives, clipping, missed focus, unexpected activation and visible warnings in each theme. Compare the displayed foreground and background using [text contrast guidance](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) and [non-text contrast guidance](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html). Check selector keys against the [combobox interaction guide](https://www.w3.org/WAI/ARIA/apg/patterns/combobox/).
3. With capture approved, point the optional `SH_CAPTURE` setting in `qa/browser.cjs` at an existing private directory you own outside the project (mode 0700). Each run uses a new private subdirectory for the isolated demo PNGs. Collect welcome, review, dashboard, curve, lighting, display, automation, health and Quick view examples. Capture both width extremes where practical. Keep the demo label visible. Inspect images for personal paths, tokens, notifications or private names before sharing. Record the build, view, viewport and scale with each image. Keep native captures separate.
4. Report each failure with the input method and exact path through the UI. Record missing screen reader, platform, gamepad, display and screenshot evidence explicitly. A passing DOM or keyboard fixture cannot establish native usability.

### Quick view and session changes

Use a supervised SteamOS session with factory cooling. Record OS, window type, Steam Input layout, controller model and display scale. Use an unassigned profile or demo for navigation checks. Do not enable automation or change visible outputs without separate agreement.

1. Start in Desktop Mode. Open Quick view on a narrow window, a 1280 × 800 display and an external monitor where available. Check focus, large text, scroll access, peaks, stale readings, missing sensors and warnings. Use Tab, Page Up and Page Down, arrows, Enter and Escape. Check screen reader names, selected tabs and disabled controls.
2. Enter Gaming Mode with no active test. Verify controller detection, shoulder tabs, D-pad, stick, A, B and the search keyboard. Try a held button, controller removal, reconnect, loss of focus and return. A held input must never confirm a setting. Check the default Back selection and cancellation without a settings change.
3. Choose a profile, colour, brightness of zero and a saved LCD design for review. Stop before Apply. Check that saved profiles, outputs and permissions are unchanged. Try unavailable hardware and an incomplete screen draft. With separate permission, test the automatic switch toggle, check its inclusion choices and restore the agreed preference.
4. Return to Desktop Mode. Check the tray, second launch, keyboard, fresh readings and the actual saved settings. Record unsupported input paths, lost focus or duplicated presses. Repeat in the reverse order. Cover resume separately under the operator checklist.

### Measuring a reference PC

These optional tools live in the source checkout under `qa/`. They stay outside the installed application. Obtain approval for the test session first. Never use experimental cooling for game benchmarks. Close any active test, verify normal factory control independently and keep it unchanged throughout. Stop for missing or stale telemetry, unexpected heat or uncertain control. Do not interrupt safety monitoring to improve a result.

Use the same OS, driver, renderer, display mode, power policy, ambient conditions, software versions, launchers, route through the game, capture tool and sampling interval. Record model and board revision, sensor and device count, app build and settings, window state, trial order, warm-up, duration and any interruption. Exclude paths, PIDs, serials, private titles and raw logs from shared results. Report each trial as well as the median and worst result. A missing measurement stays open.

1. Time at least three comparable cold and warm launches from activation to usable readings and responsive controls. Measure elapsed wall time separately. The process sampler begins after launch and cannot establish startup time. Record any missing sensors or permission prompts.
2. Identify the running app's process in the system monitor and check that the renderer, children, tray and any helpers are covered. Use a dedicated test session. Do not include an unrelated shared browser, the game or the measuring tool in the app total. For each separate app-owned process outside the main tree repeat `--pid` in the same command. Never elevate for measurements.
3. From the checkout run `python3 -B qa/measure.py tree --pid PID --phase idle --seconds 60 --interval 2` with the selected PID. Repeat three times each at idle, minimised, switching and gaming using the matching phase name. For stability use phase `soak` over 24–72 h with a suitable interval, e.g. 60 s. Record crashes, warnings, restarts, growth and configuration changes. Never leave an active control test unattended.
4. CPU uses user and system time as a percentage of one logical CPU. Memory uses proportional set size in decimal MB. Verify process counts and record unmatched overhead separately. A null total, unreadable branch, membership change or incomplete renderer coverage needs investigation. Matched CPU alone cannot qualify a run. Sampling can miss short-lived children. See [process counters](https://man7.org/linux/man-pages/man5/proc_pid_stat.5.html), [memory accounting](https://docs.kernel.org/filesystems/proc.html) and [child enumeration limits](https://man7.org/linux/man-pages/man5/proc_tid_children.5.html).
5. Separately record refresh intervals, stale periods and USB transfer counts and byte totals per endpoint per second for comparable idle, dashboard, profile and approved LCD workloads. Use only already authorised aggregate counters. Keep traffic contents private. Mark unavailable if counters are inaccessible. Never enable USB tracing, grant permissions or upload graphics as part of the sampler.
6. Capture the same timed game segment with the app closed including the tray, then with the app running. Alternate trial order. Use at least three matched pairs. Export one positive frame duration in milliseconds per line, with optional first line `frame_ms`. Use separate files, up to 64 MiB and two million frames per run. Values over 60 seconds require separate investigation. Do not discard stutters. Compare with `python3 -B qa/measure.py frames --pair off1 on1 --pair off2 on2 --pair off3 on3`. Check run lengths, average FPS, median, p95, p99 and maximum frame time. Impact is the percentage loss in average FPS relative to the closed run. Review variability and frame pacing even when the average meets the goal.

For each comparable workload report the equal-weight mean of the paired FPS losses, the median, the worst pair and every individual result. A gain has a negative sign. Keep games, launchers and hardware configurations separate. If durations or scenes differ, retain the results as inconclusive and repeat the full pair. A simulated hidden window measures backend requests only. It cannot qualify minimised CPU or whole-app memory.

Proposed targets are below 1% idle CPU, below 0.5% minimised, below 250 MB total idle memory, startup under 3 seconds, normal sensor refresh every 1–2 seconds and average FPS loss below 1%. Report all deviations. Acceptance requires no unhandled crashes, lost settings or incorrect targets.
