# System Harbour

**Built on SteamOS. Not tested on any other operating system.**

System Harbour is a desktop fan controller for SteamOS. View temperatures and fan speeds, customise cooling profiles and manage lighting on compatible hardware.

## 1.9.0-beta.44 for SteamOS

Beta.44 adds a separately approved liquidctl environment for compatible SteamOS installations. Use **Settings → Diagnostics → Check installed dependencies** to review the driver, then **Open existing repair tools** if needed. The app update leaves optional dependencies alone.

**Before updating**, save recordings and back up profiles. Stop all tests, check factory cooling and close the GPU administrator session. If permanent GPU authorisation is installed, the changed helper requires a one-off **Settings → Authorisation → Repair / update** before GPU control. The updater leaves system permissions alone.

- Set per-device brightness and behaviour in the lighting editor. Duplicate a profile before experimenting. Saving a profile and applying it to hardware are separate actions.
- Review the startup profile, automatic switching and manual holds. A still image upload needs separate permission.
- In **Settings → Hardware**, review a timed light or screen test. Confirm the physical result by eye. Cooling tests are separate and require supervision.
- See the [setup and recovery guide](RELEASE.md) and [development checklist](DEVELOPMENT.md) for details, evidence and open checks.

### Game and desktop brightness

If the Kraken stays dark when a game starts, open **Settings → Profiles**. Enable automatic profile switching and **Follow profile brightness**. Save a brightness for your desktop and each game profile. You can use 0% on the desktop. Leave **Follow saved screen mode** off to change only brightness. Both options start off for existing installations.

Use **Quick view** to check temperatures and review a saved profile. **System health** adds workload comparisons, a read-only cooling check and optional local trends.

## Try the beta

1. Download the [System Harbour SteamOS ZIP](https://github.com/viperboothy/System-Harbour/releases/tag/v1.9.0-beta.44) and extract the entire archive in SteamOS Desktop Mode.
2. Keep both desktop launchers beside the Application Files folder. Open **Install System Harbour**, then **Run System Harbour**. Review any prompts for dependencies or device permissions.
3. Check that the displayed hardware and sensor readings match your PC before applying changes.

## Updating System Harbour

From beta.38, **Settings → Updates** checks published GitHub releases, including betas, when requested. Review the notes, download and verify the package, then stop tests and verify factory cooling before confirming **Install and restart**. The app retains your profiles and saves a rollback snapshot. For older versions or a release that changes the package layout, use the ZIP installer.

Beta.39 adds optional startup checks, stable or beta channel selection and **Restore a previous version** for compatible snapshots. Back up profiles before rolling back. Retain a known-good ZIP for recovery.

## Packaging releases

Publish a GitHub release or prerelease from a tag that includes the packaging workflow. GitHub Actions builds the SteamOS ZIP from that tag and attaches it to the release. To check the package without publishing, run **Package SteamOS release** from the Actions tab.

Git archives exclude the regression tests. Clone the repository to run them from `Application Files` with `python3 -m unittest -q`.

## Cooling precautions

This is experimental software. Keep factory cooling active until you have verified device support. Test changes under supervision, avoid running competing fan controllers and keep GPU safety advisories enabled. Restore factory settings if readings become stale or fans behave unexpectedly.

## Documentation

- [Beta checklist and remaining hardware tests](Application%20Files/BETA_TESTING.md)
- [Hardware compatibility](Application%20Files/COMPATIBILITY.md)
- [Version history](Application%20Files/README.md)
- [Reporting a bug](Application%20Files/BUG_REPORT.md)
- [Privacy](Application%20Files/PRIVACY.md)
- [Third-party components](Application%20Files/THIRD_PARTY.md)

Remove personal details from logs before posting a public issue.
