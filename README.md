# System Harbour

**Built on SteamOS. Not tested on any other operating system.**

System Harbour is a desktop fan controller for SteamOS. View temperatures and fan speeds, customise cooling profiles and manage lighting on compatible hardware.

## Try the beta

1. Download the System Harbour ZIP from GitHub Releases and extract the entire archive in SteamOS Desktop Mode.
2. Keep both desktop launchers beside the Application Files folder. Open **Install System Harbour**, then **Run System Harbour**. Review any prompts for dependencies or device permissions.
3. Check that the displayed hardware and sensor readings match your PC before applying changes.

## Updating System Harbour

From beta.38, **Settings → Updates** checks published GitHub releases, including betas, when requested. Review the notes, download and verify the package, then stop tests and verify factory cooling before confirming **Install and restart**. The app retains your profiles and saves a rollback snapshot. For older versions or a release that changes the package layout, use the ZIP installer.

## Packaging releases

Publish a GitHub release or prerelease from a tag that includes the packaging workflow. GitHub Actions builds the SteamOS ZIP from that tag and attaches it to the release. To check the package without publishing, run **Package SteamOS release** from the Actions tab.

Git archives exclude the regression tests. Clone the repository to run them from `Application Files` with `python3 -m unittest -q`.

## Cooling precautions

This is experimental software. Keep factory cooling active until you have verified device support. Test changes under supervision, avoid running competing fan controllers and keep GPU safety advisories enabled. Restore factory settings if readings become stale or fans behave unexpectedly.

## Documentation

- [Hardware compatibility](Application%20Files/COMPATIBILITY.md)
- [Version history](Application%20Files/README.md)
- [Reporting a bug](Application%20Files/BUG_REPORT.md)
- [Privacy](Application%20Files/PRIVACY.md)
- [Third-party components](Application%20Files/THIRD_PARTY.md)

Remove personal details from logs before posting a public issue.
