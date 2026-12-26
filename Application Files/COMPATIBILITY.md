# Compatibility matrix — 1.9.0-beta.37

Feature-level status, not certification. Runtime detection, permissions and device validation take precedence. No new physical hardware has been tested in this release.

| Family | Implemented path | Validation status |
|---|---|---|
| NZXT Kraken Elite 2023 | liquidctl, cooling telemetry, existing LCD and RGB | Previous owner observations only; revalidate this release |
| NZXT 2023 RGB controller | liquidctl RGB | Previous owner observations only; revalidate |
| AMD Radeon RX 9070 XT | amdgpu telemetry, supervised experimental fan controls | Owner reported background cooling working in earlier beta; gaming/unattended not validated |
| Other AMD GPUs | Runtime hwmon / firmware capability detection | Untested per model |
| NVIDIA / Intel | Read-only monitoring when supported sensors are present | Untested per model; no fan-control claim |
| Corsair / ASUS / EVGA | Compatibility discovery | Detection-only / experimental; no added fan control |
| Motherboard fans | Read-only detection | No new write support |
| RAM / GPU / peripherals via OpenRGB | Device and effect-specific controls | Dependent on installed backend and individual devices |
| V-Color Manta XSky DDR5 (`TMXSAL1660830KWK`) | Optional motherboard SMBus access repair for ENE SMBus DRAM | Exact kit and adapter match required. Live SteamOS validation pending |
| SMART storage | Local read-only checks, optional approved access | Per device and OS permissions |
| SteamOS Gaming Mode | No dedicated integration | Requires physical testing |

Report a model, firmware, driver, OS and feature-level evidence separately. Mock and automated results must never grant physical validation or unattended cooling approval.

### RAM access repair

The repair targets the AMD PIIX4 SMBus controller with PCI ID `1022:790b`, subsystem `1043:8877`, port 0 at `0b00`. It does not depend on a fixed Linux bus number. Unknown or mixed RAM kits and other adapters are outside the automatic repair scope. An access check alone cannot confirm that OpenRGB has detected each module or that the LEDs respond.
