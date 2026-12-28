# System Harbour 1.9.0 implementation and release checks

29 December 2026. Baseline 5582154. The numbers below correspond to the 32-point release checklist. The regression cases in the beta.39 review are tracked separately. Done means the stated check passed at the indicated level only. Open, failed, blocked and untested are distinct. No simulated command is physical evidence.

| Ref | Work and acceptance check | Status |
| --- | --- | --- |
| Audit | Compare deployed runtime, source, upstream branch and release tag, preserve updater file list | Done, 39 managed files match |
| 01–09 | Replay 12 transitions, zero and opt-outs, identity, busy retries, duplicates, overlap, screen-only retry, edit preservation, tray and dashboard | Done in software, 12-transition fixture passed, physical checks open |
| 40.1 | Salvage invalid profile lists, block accidental writes, explain failure, preserve original and offer recovery | Done in software, failed in beta.39 |
| 40.2 | Keep visible port, preview, identity and command aligned, disable absent targets | Done in software, failed in beta.39 |
| 40.3 | Temporary tray off and restore, no implied LCD writes or saved changes | Done in software, failed in beta.39 |
| 40.4 | Inactive saves do not reset automation, history, lighting or display | Done in software, failed in beta.39 |
| 40.5 | Follow, custom, unchanged, names, groups, capability-aware 0–100%, colour integrity, undo, backup, reconnect and unknown device preservation | Done in software, awaiting real LEDs |
| 40.6 | Partial outcomes and retry failed targets only, anonymised report | Done in software, failed in beta.39 |
| 10 | Opt-in coolant, static and previously verified GIF recall, repair authorisation, skip duplicate uploads | Done in software. Test real uploads and reuse separately |
| 11 | Startup vs desktop choice, manual hold, stable conflict clearing, reconnect and resume | Done in software. Live power and connection changes untested |
| 12 | Preview and inclusion controls, edit vs active, duplicate, rename, assignments, default protection, comparisons and backups | Done in software and demo browser |
| 13 | Driver evidence, accurate watchdog freshness, per-GPU recovery checks and persistent warnings | Done in fixtures. Verify service and driver on the selected GPU |
| 14 | Stale or missing sensors, lost service, competing tools, failed or interrupted control and recovery | Done in simulations. Blocked for supervised tests pending consent |
| 15 | Both DIMMs and exact repair limits, retain Off and manual stop | Two endpoints detected. Physical output, repair, cold boot and resume untested |
| 16 | Prioritised recommendations, evidence, duplicate clearing, SMART cache age and permission failure | Done in software. Real drive failure and administrator denial untested |
| 17 | Timed event history, trigger, target, retries, sanitised copy | Done in software. Review exported text before sharing |
| 18 | GitHub discovery, incomplete/offline checks, SHA-256, install, restart, stopped recording protection | Beta.43 public package, older updaters and live upgrade verified. Recheck each new public asset |
| 19 | Rollback chooser, interrupted switch, first-launch checks, backup retention and manual recovery | Done in isolation. Power interruption and native recovery untested |
| 20 | Single Settings, diagnostics, focus, scaling, accessible controls, keyboard, controller, visible test warnings and cancellation | Demo browser passed. Native scaling, gamepad, tray and exhaustive interaction review open |
| 21 | CPU, memory and polling at startup, idle, minimised, switching and gaming | Demo and short desktop sample complete. Controlled idle, minimise, USB traffic and games untested |
| 22 | Stage regression suites, demo browser and updater tests, record failures and skips separately | Done for beta.40 through beta.43. Repeat for later builds |
| 23 | AM5 + available AM4, pump, hub, DIMMs, GPU, fan and LCD, real games and tray, reboot, suspend, recovery | Read-only detection completed on one system. Blocked for disruptive tests pending consent. Other platforms untested |
| 24 | Isolated clean install, beta.38 and beta.39 upgrades, backups, restore, rollback, uninstall | Done in isolation including graphic and file permissions. Native install and full service lifecycle untested |
| 25 | Signature policy, custody, provenance, package allowlist, privacy, permissions and dependency audit | Package, helper, digest, privacy and selected dependency checks complete. Signing policy, transitive dependencies and independent review open |
| 26 | Changelog, user guides, compatibility, privacy, licence, credits, evidence and limitations | Guide, notes, privacy, credits and compatibility updated. Project licence and integration rights open |
| 27 | Gaming Mode transition, quick profile selection and navigation | Quick view implemented. Real SteamOS Gaming Mode and controller untested |
| 28 | Hardware Test Centre, identify, countdown, cancel, results, protected restore and supervised calibration | Timed checks and supervised controls implemented. Physical calibration, suggestions and recovery need validation |
| 29 | Evidence-based workload comparisons, no unsolicited hardware changes | Workload advice implemented in software. Real game comparison untested |
| 30 | Comparable local history, retention and deletion | Local history and retention controls implemented. Long-term soak untested |
| 31 | Distinguish detected, monitored and physically verified support per family | Matrix updated. No additional physical support claims |
| 32 | Manual updates, optional automatic notifications and channel preferences | Done for beta.43 on beta channel. Stable ignores prereleases |
| RC | Complete feature, security, upgrade, performance and physical evidence, no major faults | Blocked pending evidence |
| Stable | Review release readiness and obtain separate explicit publication approval | Blocked |

Beta.40 addresses data loss, target identity, device controls and evidence. Beta.41 covers profile management, automation and tests. Beta.42 covers monitoring, cooling recovery and performance. Use further betas for any remaining issues. Test before advancing. Preserve the 39-file runtime and keep release assets free of local settings, credentials, test data and development files.

## Beta.40 evidence

934 tests passed, with Node enabled. Initial suite caught a test coupled to an old callback name. The replacement executes the temperature-mode guards. A headless Chromium demo visited eleven settings panes, exercised the numeric brightness input, stopped recording protection and checked page widths from 375 to 1280 pixels. Isolated fresh install and beta.38 / beta.39 update fixtures matched 39 files, launched the demo, kept profiles and exercised rollback and removal. This does not verify the published GitHub feed, physical response or native game sessions.

## Beta.41 evidence

960 tests passed both in the development environment and under SteamOS Python with Pillow available. Checks used disposable homes and mocked hardware. The first native pass identified assumptions about Pillow and the existence of system-wide GPU authorisation. Test-only paths now isolate those host files and explicitly check refusal before simulating revocation. Headless browser checks covered starting and cancelling a countdown, early Stop and timed restoration. The demo tests verified selection and result reporting, not physical brightness. Offline upgrades from beta.39 and beta.40 passed. Rollback to software without independent lighting is refused when such profiles are present. Re-test the welcome wizard and supervised recovery on real hardware.

## Beta.42 evidence

977 tests passed in each isolated environment. The browser smoke test and offline clean install, upgrade from beta.38 through beta.41, rollback and uninstall checks passed. Changes cover stale or delayed readings, recovery after interruptions, permission failures, history limits, hidden-page redraws and supervised fan test prompts. Permanent GPU authorisation needs a separate repair after upgrade. The follow-up review found edge cases in lighting restoration, legacy rollback and group cooling consent. Keep this stage internal.

## Beta.43 evidence

1,000 automated tests passed in each of two isolated environments, including SteamOS Python. No skipped cases. The first review exposed several release issues. The fixes invalidate obsolete lighting evidence on partial writes, end a temporary backlight change before a picture-only action, detect the loss of the first GPU sample, keep group consent local, freeze reviewed speeds and targets, and reject incompatible rollback settings. The original failure cases now pass in fixtures. A browser assertion expected old demo wording and was updated after checking both the visible result and event log. Demo mode no longer polls for unavailable GPU service status or update preferences.

Headless Chromium opened all eleven settings panes and checked labels, narrow layouts, recording protection, individual levels, timed restoration, early stop, cancellation and simulated Quick view controls. Separate probes exercised profile changes, recovery and calibration cancellation. These checks do not cover every possible control combination. Isolated clean installation and upgrades from beta.38 to beta.42 retained a sample graphic, profile and private file modes. Restore, rollback and removal passed. The updater harness substitutes inactive GPU service status and uses a temporary home. It cannot exercise service activation or prove a live restart.

## Reproduce and decide

- With Node and Python available, run `python3 -B -m unittest discover` from Application Files under a disposable user home. Check for skips. Use a test system without active hardware sessions.
- From the repository root run `node qa/browser.cjs` with Playwright and Chromium, then `python3 -B qa/performance.py` for a synthetic backend sample.
- Run `python3 qa/upgrade.py HEAD` in a full clone. Add `--published` only when HEAD is the public release commit and the SteamOS ZIP is ready. The older updater checks GitHub, downloads and validates the package. The harness compares the full set of extracted bytes with a local archive before the isolated switch.
- Record the published digest, native results and failed or missed checks separately. A beta is not an unattended cooling qualification. Do not promote to a release candidate while the native safety and release checks above remain open.

## Beta.43 public verification and beta.44

The published beta.43 ZIP matched its Git tag. Both beta.38 and beta.39 found, downloaded, verified and installed it under isolated homes. The live upgrade also matched all 39 files, retained profiles, created a rollback snapshot and restarted. The versioned GPU helper remained separate.

During the dependency review, a working liquidctl version command masked incomplete SMBus support. Beta.44 adds a method check, an isolated SteamOS installer and legacy selection recovery. The first browser run also exposed a collapsed repair section. Tests now operate the repair shortcut and verify the intended action is visible. Clean driver setup, cancellation, checksums, dependency validation, command version, Kraken source verification, reinstall and previous driver selection were tested in a temporary home on SteamOS. No new physical control qualification is claimed.
