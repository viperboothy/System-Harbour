# System Harbour

**Built on SteamOS. Not tested on any other operating system.**

System Harbour is a desktop fan controller for SteamOS. View temperatures and fan speeds, customise cooling profiles and manage lighting on compatible hardware.

## System Harbour 2.0.0-beta.2 for SteamOS

[Download the signed public beta](https://github.com/viperboothy/System-Harbour/releases/tag/v2.0.0-beta.2) · [Verify the files](RELEASE.md#verify-the-beta) · [Check device support](Application%20Files/COMPATIBILITY.md)

**Start with the demo.** This is a software testing beta. Physical device support, sustained operation, monitoring accuracy and recovery on real hardware still require supervised testing. Keep factory cooling in use. A normal launch with existing settings can initialise devices and apply saved choices.

### What changed

**Beta.2 fixes a lockup after applying a saved profile.** The cooling progress window now appears above Profiles. You can see the result, choose Close and keep using the app. Stop remaining steps is available while commands run. Earlier changes can still be active.

**Upgrading from beta.1** requires the [verified full package](RELEASE.md#verify-the-beta). The original updater trusts its own release only.

- The dashboard opens with CPU, GPU, coolant and pump readings, the active profile and three shortcuts. **Details** opens history and layout controls.
- The sidebar gives each main feature one home. **Cooling** separates the overview, device controls and curve design. **Lighting** separates effects, device choices and synchronisation. **LCD Display** keeps the screen controls and layout designer together.
- **Profiles** separates saved choices and automatic switching. Review the active rule or pause switching. **System health** collects diagnostics and local history.
- New installations start with guided setup. Back up existing preferences and recordings before any change. Custom screen layouts and multi-source cooling rules are previews.

### Try the interface first

Follow the [signature check](RELEASE.md#verify-the-beta) before extracting the complete signed SteamOS ZIP in Desktop Mode. In the extracted folder run the following command with a separate test home.

```sh
demo_home="$(mktemp -d)" && HOME="$demo_home" python3 -B "Application Files/controller.py" --demo --no-auth --browser
```

The demo uses simulated devices. Review the [installation and recovery procedure](RELEASE.md#installing-and-recovering-a-reviewed-20-build) before considering a manual installation. Older 1.x updaters cannot authenticate the 2.0 package. Keep an independently verified working installer and a separate backup.

### Previous beta

The [1.9.0-beta.44 release](https://github.com/viperboothy/System-Harbour/releases/tag/v1.9.0-beta.44) remains available. Check driver requirements in **Settings → Diagnostics**. The 2.0 package leaves optional drivers and system permissions alone.

## Packaging releases

The 2.x workflow verifies the signed ZIP against the release commit. It cannot sign or upload a package. The [publisher key](RELEASE.md#publisher-verification-and-owner-handoff) for this beta applies only to 2.0.0-beta.2. The legacy ZIP job applies only to 1.x tags.

Run `python3 -B qa/package_check.py` in a checkout for an offline layout check. The SteamOS release ZIP excludes development files and tests. The source tree includes tests and QA tools.

## Cooling precautions

This is experimental software. Keep factory cooling active until you have verified device support. Test changes under supervision, avoid running competing fan controllers and keep GPU safety advisories enabled. Restore factory settings if readings become stale or fans behave unexpectedly.

## Documentation

- [Beta checklist and remaining hardware tests](Application%20Files/BETA_TESTING.md)
- [Hardware compatibility](Application%20Files/COMPATIBILITY.md)
- [Version history](Application%20Files/README.md)
- [Reporting a bug](Application%20Files/BUG_REPORT.md)
- [Privacy](Application%20Files/PRIVACY.md)
- [Third-party components](Application%20Files/THIRD_PARTY.md)

Use the [private reporting checklist](Application%20Files/BUG_REPORT.md). Keep raw logs, profile exports, device identifiers and screenshots containing personal information private.
