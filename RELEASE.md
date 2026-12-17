# System Harbour v1.9.0-beta.36

This SteamOS prerelease includes the beta.35 update that honours saved LACT service-stop approval during qualified GPU startup.

- The SteamOS ZIP omits the standalone backend benchmark and all 114 regression test scripts. The regression tests remain in the source repository.
- Upgrading removes the installed benchmark after saving a rollback snapshot.

Extract the entire SteamOS ZIP in Desktop Mode. Open **Install System Harbour**, then **Run System Harbour**.

Verified a fresh install, beta.35 upgrade, rollback and uninstall in isolation. The upgrade on the SteamOS desktop opened beta.36 and retained all four saved profiles and existing settings. Two GPU authorisation tests failed in both beta.35 and beta.36 on the test host. Physical cooling behaviour was outside this verification.

SHA-256 for the SteamOS ZIP

`7f17aa2188ecba6f62616a56d7330ec6b0fb3e8934e03742976d992c58a7d372`
