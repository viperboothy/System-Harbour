# System Harbour v2.0.0-beta.2

**Public testing beta for SteamOS.** The [interface guide](README.md#what-changed) covers the new dashboard, sidebar, lighting, cooling and profile screens. The [compatibility matrix](Application%20Files/COMPATIBILITY.md) explains where physical checks are outstanding. Use simulated devices first and leave factory cooling active. This build has no physical hardware qualification.

## Verify the beta

Use the three files below from the [beta.2 release](https://github.com/viperboothy/System-Harbour/releases/tag/v2.0.0-beta.2). The ZIP has two desktop launchers and the full application. GitHub's automatic source archives are for developers.

- `System_Harbour_SteamOS_v2.0.0-beta.2.signed.zip`
- `System_Harbour_SteamOS_v2.0.0-beta.2.signed.zip.sig`
- `System_Harbour_v2.0.0-beta.2.pub`

Obtain the owner's public key fingerprint through a separate trusted channel. The release lists the expected fingerprint as `SHA256:tlfgJgF4xYWWYEkA7uC1HOTen4h+f9yT3pB9jP2Y/Ts`. A key and fingerprint from the same download site alone cannot establish the publisher's identity.

In the download directory, run the following command and compare the complete result with the independently confirmed fingerprint.

```sh
ssh-keygen -lf System_Harbour_v2.0.0-beta.2.pub -E sha256
```

If it matches, verify the ZIP before extracting it. These commands use the local OpenSSH verifier in a Bash shell.

```bash
(
  set -eu
  key=System_Harbour_v2.0.0-beta.2.pub
  zip=System_Harbour_SteamOS_v2.0.0-beta.2.signed.zip
  signers="$(mktemp)"
  trap 'rm -f -- "$signers"' EXIT
  printf 'publisher@system-harbour namespaces="release@system-harbour" %s\n' "$(cat "$key")" > "$signers"
  ssh-keygen -Y verify -f "$signers" -I publisher@system-harbour -n release@system-harbour -s "$zip.sig" < "$zip"
)
```

Stop if a file is missing, the fingerprint cannot be confirmed or OpenSSH fails. After successful verification, [try the demo](README.md#try-the-interface-first) or follow the [manual installation and recovery steps](#installing-and-recovering-a-reviewed-20-build). Keep a trusted copy of your previous package. The 1.x updater cannot authenticate this beta. No digest-only installer is provided for 2.0.

## Previous release · v1.9.0-beta.44

The following 1.x instructions are retained for existing installations. For the new beta use the [2.0 upgrade guide](#upgrade-contract-for-20-development-builds).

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

**For beta.1 users**, download and [verify the full beta.2 package](#verify-the-beta) and use the [manual installation procedure](#installing-and-recovering-a-reviewed-20-build). Beta.1 accepts its own version only. The publisher fingerprint is unchanged. A future release needs separate approval.

For releases supported by your installed updater, open **Settings → Updates → Check for updates**. Review the release notes and choose **Download and verify**. Stop all tests, verify factory cooling and close any GPU administrator session. Save your work, confirm and choose **Install and restart**.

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

## Upgrade contract for 2.0 development builds

Version 2.0.0-beta.2 is approved for public beta testing. Keep the application folder intact. Beta.38 and later can read the unchanged 39-file package layout. For an older updater, changed layout or transition to publisher signatures, use a separately authenticated complete SteamOS ZIP and the manual installer. Stop tests and verify factory cooling, close administrator sessions, back up configuration and exit the tray first. A release ZIP does not replace optional drivers or grant permissions.

The manual installer compares every staged application file with the authenticated source before it replaces anything. It records the recovery point, installs the startup guard first, checks the resulting files and replaces the generated launchers. Keep the package available until the application reopens. This file check depends on having authenticated the package first.

If an install or rollback stops during replacement, leave the guard in place. The application may refuse to open. During a return from an older version its main script may also be temporarily missing. After the [cooling, service and exit checks](#if-an-update-fails), use `~/.local/bin/system-harbour-maintenance recover --factory-cooling-verified` to restore the previous complete application snapshot. Check the launchers and selected driver separately. If the command is unavailable, recovery fails, a launcher is missing or a first installation was interrupted, rerun the complete trusted installer. Never clear the guard by hand.

For a rollback keep a backup of current settings. Pre-.39 software cannot preserve separate Kraken choices. Pre-.40 cannot show pending GPU recovery reminders or safely interpret per-device lighting and desktop startup rules. Pre-.41 lacks foreground-only and automatic still-picture choices, pre-.42 always saves 60 drive snapshots, and pre-.44 cannot use a selected managed driver. Review settings before choosing the target. Treat unrecognised formats as incompatible.

### Installing and recovering a reviewed 2.0 build

1. **Keep a working copy.** Before a change, save recordings, create a local profile backup and keep a separate private copy of your settings. Check the selected driver and the path of any custom command. Stop hardware tests, close administrator sessions, verify the actual cooling mode, then quit completely including the tray. Never install during a hardware operation.
2. **Authenticate first.** Earlier digest-only clients cannot verify the 2.0 publisher. The first upgrade requires a complete ZIP authenticated outside those clients using a trusted verifier and an independently confirmed public key. If either is missing, keep the installed version. Do not rename a signed asset to make an older updater accept it.
3. **Install the entire verified package.** Extract it in Desktop Mode. Keep both desktop launchers next to `Application Files`, then open **Install System Harbour**. The installer preflights the three version locations, keeps an existing explicit driver argument and takes a snapshot when replacing an intact installation. Optional drivers, the Qt window, detector permissions and the GPU service have separate setup paths. A changed root helper requires a separately authorised repair before control.
4. **Review first launch.** A fresh setup pauses device startup across cancellation and restarts. Choose discovery only when ready. Review optional checks, permissions, lighting and display preferences, a first profile and launch settings. Finish saves reviewed preferences. A previous installation retains its saved startup choices and can initialise devices when launched. Decline unneeded permissions. Confirm actual device selection and fresh readings before using a control.
5. **Recover individual settings.** Workspace defaults reset the dashboard and studio libraries. Use a normal backup for profile and workspace recovery. Restores take effect on full restart with automatic profile switching, screen recall and profile-based GPU startup disarmed. Recheck permissions, device assignments and startup choices separately. A private `backups/settings-before-…` directory preserves local originals when available. It may contain damaged data, login details and old approvals. Never import the directory as a permissions grant.
6. **Recover the application separately.** Review a compatible snapshot in Updates. Revoke permanent GPU authorisation before rollback. Finish or repair first-run setup and resolve damaged launch preferences before choosing a legacy writer. A 2.0 workspace can remain on disk for a later return. Extended automation and per-profile display preferences require a compatible profile copy before a 1.9 rollback. Resolve a pending 2.0 restore in 2.0 first. Unknown formats stop rollback. Never edit the version, delete a guard, bypass a compatibility check or discard newer choices to force installation.
7. **Remove deliberately.** Review persistent RAM access, device rules and any other OS changes separately. Revoke the permanent GPU helper first. On an installed desktop with KDialog, launch the removal review in Settings, check what stays, then quit fully before entering the confirmation shown by the separate window. Cancelling keeps the installation. Personal settings, snapshots, dependencies and the maintenance command remain. Resolve any pending recovery before removal.

| Symptom | Action |
|---|---|
| Offline, cancelled download or unknown publisher | Keep the working application. Review the release channel and use a separately trusted recovery source. Do not disable verification. |
| Setup or migration paused | Keep the original files. Review the named settings in General. Recover only the unreadable preferences, quit and reopen. If the format is newer, use a compatible application. |
| Older maintenance command retained after rollback | Keep your current configuration and snapshots. After the cooling and exit checks, reinstall the complete reviewed package. Avoid mixing individual files. An incompatible command can prevent migration, update or recording a cooling warning. |
| Restore failed or stopped | Keep the pending backup and private recovery copies. Check storage and the version that wrote the backup. An interrupted restore is revalidated on the next full launch. Confirm the active settings and inspect the startup choices before resuming automation. |
| Optional installer interrupted | Rerun the same reviewed installer in your desktop account. It checks for interrupted work and retains the previous environment. Review `.backup-…` and `.incomplete-…` directories privately before any manual cleanup. A failed repair may need free space or a supported Python build. |
| Launcher or desktop entry unrecognised | Installation stopped before replacing the application. Keep your existing command or shortcut. Check its owner and location, save a private copy and resolve the name conflict before retrying. The installer reads the driver argument from earlier generated launchers without running them. |
| Missing second DIMM, changed controller or stale sensor | Leave the target unchanged. Check its identity, driver, detector approval and connection. A deliberate OpenRGB stop persists until an explicit reconnect. Review failed targets individually. |
| Cooling command lost or a reset accepted | Stay at idle. Stop the test and check controller ownership, driver state and actual fan or pump response. Keep the warning open until factory recovery is independently verified. Never disconnect essential cooling while powered. |
| Removal or rollback blocked by a GPU reminder | Review the exact card and verify physical factory recovery before acknowledging. Acknowledgement records your review only. If the card is absent or the warning is unreadable, keep the record and obtain supervised help. Do not edit or discard the warning to proceed. |

### Publisher verification and owner handoff

The public beta uses an [OpenSSH detached signature](https://man.openbsd.org/ssh-keygen.1) over the exact ZIP bytes using the [SSHSIG format](https://github.com/openssh/openssh-portable/blob/master/PROTOCOL.sshsig). The verifier uses the identity `publisher@system-harbour`, namespace `release@system-harbour` and an installed list of Ed25519 public keys scoped to inclusive public version ranges. The installed policy accepts one publisher for v2.0.0-beta.2 only. The private key stays outside the project. Later versions require a separate publisher decision. Cross-machine verification, key rotation and recovery exercises remain open.

1. Restrict changes to release code, publisher policy, workflow and tags to reviewed owners. Agree who may approve, prepare, verify, sign externally and publish. Keep signing custody and protected recovery copies outside the checkout, CI, diagnostics and release payload. Confirm the public key fingerprint through an independent channel. Include only reviewed public verification material in a trusted build.
2. Test a real, independently signed sample with the intended verifier on SteamOS and a second trusted system. Record success, wrong identity or namespace, out-of-range version, changed ZIP, missing signature, damaged signature and unavailable verifier. Include an authorised overlap and retirement exercise. Inert fixtures and mocked success cannot meet this gate.
3. Agree on an exact commit and tag. Check all runtime versions, the package manifest, licences, notices, dependency evidence, release notes, actual screenshots and acceptance records. Review SHA-256 and size for both files. For this beta the two names are `System_Harbour_SteamOS_v2.0.0-beta.2.signed.zip` and the same name plus `.sig`. Never attach a second legacy `.zip` for that tag. Public tags use stable, beta or RC syntax. Alpha builds remain private.
4. From a separately trusted checkout of the reviewed release, verify the two owner-supplied files **before extraction or publication**. Use the exact tag and local file paths. This check requires the correct public key and detached signature.

```bash
tag=v2.0.0-beta.2
asset="System_Harbour_SteamOS_${tag}.signed.zip"
python3 -B qa/package_check.py "$asset" --tag "$tag" --signature "$asset.sig" --compare-checkout
```

5. The verifier checks the signature before processing archive members. It then checks version agreement, structure, sizes, installer lists, source syntax and file contents against the trusted checkout. A structural check without a tag cannot authenticate a release. A release digest by itself cannot identify a publisher. The first trusted verifier must come from a separately authenticated source. Never execute a verifier extracted from an untrusted download.
6. Obtain explicit approval for the precise artifact and channel before publication. The 2.x [workflow](.github/workflows/steamos-release.yml) uses read-only repository permissions to [list](https://cli.github.com/manual/gh_release_view) and [download](https://cli.github.com/manual/gh_release_download) the already published pair for a second check. This cannot prevent an erroneous manual publication. The [workflow permission split](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax) reserves asset upload for a published 1.x tag. Manual workflow dispatch only checks structure. Run published-asset upgrade QA only for the matching public commit after the pair is available.
7. For rotation, distribute both approved public keys in a release trusted by the old verifier before changing signers. Check the inclusive version windows and the first release only the replacement key can authorise. For loss or suspected compromise, freeze publication, withdraw affected artifacts, revoke publishing access, identify the last trusted build independently and distribute a newly verified recovery package out of band. Old installations keep their original policy until replaced. Do not trust an update signed solely by a compromised key. Repeat acceptance and obtain new publication approval.
