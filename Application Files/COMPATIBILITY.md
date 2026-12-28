# Compatibility matrix — 1.9.0-beta.44

Feature-level status, not certification. Runtime detection, permissions and device validation take precedence. Read-only discovery on one SteamOS desktop confirmed devices and some sensors. Physical control checks remain open.

| Family | Implemented path | Validation status |
|---|---|---|
| NZXT Kraken Elite 2023 | Cooling telemetry, RGB, opt-in profile brightness, approved LCD recall | Detected with pump and coolant readings. Simulated switches passed. Physical screen and resume checks pending |
| NZXT 2023 RGB controller | liquidctl RGB | USB detection only in this review. Verify each port and restoration |
| AMD Radeon RX 9070 XT | amdgpu telemetry, supervised experimental fan controls | Temperature and RPM readings available. Supervised recovery pending. No unattended or gaming control approval |
| Other AMD GPUs | Runtime hwmon / firmware capability detection | Untested per model |
| NVIDIA / Intel | Read-only monitoring when supported sensors are present | Untested per model; no fan-control claim |
| Corsair / ASUS / EVGA | Compatibility discovery and read-only sensor reports | Corsair Hydro H150i Pro XT fixtures distinguish RPM from duty. No additional control |
| Motherboard fans | Read-only detection, NCT6798 and NCT6799 RPM and PWM mode if exposed | Synthetic sensor files only. Header mapping and control unverified |
| RAM / GPU / peripherals via OpenRGB | Device and effect-specific controls | Dependent on installed backend and individual devices |
| V-Color Manta XSky DDR5 (`TMXSAL1660830KWK`) | Optional motherboard SMBus access repair for ENE SMBus DRAM | Two ENE DRAM endpoints detected. Exact kit and adapter match required for repair. Verify each LED, cold boot and resume |
| SMART storage | Local read-only checks, optional approved access | Per device and OS permissions |
| SteamOS Gaming Mode | Session hint and Quick view with standard browser gamepad input | No native gamepad integration. Session transitions need a SteamOS test |

Report a model, firmware, driver, OS and feature-level evidence separately. Mock and automated results must never grant physical validation or unattended cooling approval.

### GPU fan control advice

On systems using amdgpu, System Harbour compares the running OverDrive setting with its saved driver option and the time SteamOS started. If the evidence is incomplete, the app cannot establish whether a restart is due. An enabled setting alone cannot establish that the selected card exposes an editable curve or that the fans respond.

### RAM access repair

The repair targets the AMD PIIX4 SMBus controller with PCI ID `1022:790b`, subsystem `1043:8877`, port 0 at `0b00`. It does not depend on a fixed Linux bus number. Unknown or mixed RAM kits and other adapters are outside the automatic repair scope. An access check alone cannot confirm that OpenRGB has detected each module or that the LEDs respond.
