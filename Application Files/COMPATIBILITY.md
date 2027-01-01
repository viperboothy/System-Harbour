# Compatibility matrix

This matrix covers v2.0.0-beta.1 and its v1.9.0-beta.44 baseline. There is no physically verified 2.0 configuration yet. The earlier read-only SteamOS review recorded some device and sensor observations. It did not establish a complete OS, driver and firmware combination for certification.

| Label | Meaning for one feature |
|---|---|
| Verified | Direct physical observation on the stated model, OS, firmware and driver, with the outcome recorded |
| Supported | Implemented for a documented interface and compatible models |
| Experimental | Limited integration awaiting physical validation |
| Monitoring only | Read-only information from the available driver |
| Detected | Identified without confirmation that the feature works |
| Unsupported | No usable integration for this feature |

Settings → Hardware shows the most recent feature evidence. Missing permissions, failed detection and deliberate stops can also make an otherwise usable feature unavailable. Demo devices, mock tests and accepted commands cannot establish physical verification. A model may have several different labels.

| Model or platform | Feature and expected path | Classification | Evidence, recovery and outstanding checks |
|---|---|---|---|
| NZXT Kraken Elite 2023 | Coolant, pump and fan readings through liquidctl | Monitoring only | Pump and coolant were observed in the earlier review. Confirm fan RPM and freshness through reconnect and resume. |
| NZXT Kraken Elite 2023 | Optional LCD mode, brightness, still image, matching GIF slot and firmware-specific repair | Experimental | Software checks only. Verify brightness at zero, uploads, rotation, retry and resume. Inspect output before relying on recovery. |
| NZXT Kraken Elite 2023 | Lighting where exposed as a compatible controller | Detected | A cooler name alone identifies no lighting port. Test the separate controller where fitted. |
| NZXT Kraken Elite 2023 and compatible fan hubs | Selected idle fan test and return to factory control | Experimental | No physical recovery claim. Stop on stale data. Follow BETA_TESTING.md before a test. |
| NZXT 2023 RGB Controller | Sync and three individual ports on the model-specific liquidctl path | Supported | USB detection recorded. Test each port independently, including zero, low, full, retained Off, sibling isolation and restoration. |
| Other NZXT Krakens | Detection, telemetry and model-specific controls | Detected, monitoring only when readable, experimental control on allowlisted models | Confirm model and firmware individually. No control inferred from family or LCD size. |
| AMD Radeon RX 9070 XT | Driver-reported temperatures and RPM | Monitoring only | Previously observed. Validate exact card, driver, hotspot, load, memory and power individually. |
| AMD Radeon RX 9070 XT | Supervised firmware fan control and recovery | Experimental | Service, fan response and return to factory control need independent physical evidence. No unattended or gaming control approval. |
| Other AMD cards | hwmon readings and optional amdgpu curves | Monitoring only, experimental curves when exposed | Test each card separately. An editable curve does not establish response or recovery. |
| V-Color Manta XSky DDR5 TMXSAL1660830KWK | ENE SMBus DRAM discovery | Detected | Two endpoints were detected. Check the exact kit, adapter and both module identities. |
| Same V-Color kit | Individual lighting, adapter-specific repair, cold boot and resume | Experimental | Observe each DIMM and its sibling, manual stop, saved Off and recovery separately. |
| AM5 and AM4 reference PCs | SteamOS detection, permissions, setup, switching, restart and recovery | Experimental | Separate native acceptance runs required. One earlier desktop observation cannot qualify both systems. |
| NCT6798 and NCT6799 | Temperature, RPM, reported DC or PWM signal and control policy | Monitoring only | Synthetic files checked. CPU, CPU optional, chassis, radiator and pump header mapping are unverified on each board. Writes unsupported until qualified. |
| Corsair AIO and controllers, ASUS and EVGA coolers | liquidctl family detection and read-only status where readable | Detected or monitoring only | Corsair Hydro H150i Pro XT fixture distinguishes RPM and duty. Additional cooler control unsupported. |
| ASUS Aura, GPU lights, compatible memory and other OpenRGB devices | Per-device effects and optional individual LED colour | Experimental | Requires a usable mode, unique identity and connected backend. Check actual output and manual stop per endpoint. |
| NVIDIA and Intel GPUs | Driver readings from hwmon and optional NVIDIA tools | Monitoring only where exposed | Test each model. Fan control unsupported. |
| SMART storage | Local queries and optional approved access | Monitoring only | Device and permissions dependent. Respect the separate history limit and deletion setting. |
| SteamOS Gaming Mode | Standard browser gamepad input and Quick view | Experimental | Physical controller, keyboard, scaling and both session transitions remain untested. |
| Other Linux distributions | Native deployment and hardware integration | Unsupported for this release | Deferred until after SteamOS qualification. |

For each physical observation record the model, board revision where relevant, SteamOS build, firmware, driver version, app build, one feature, expected and observed behaviour, recovery evidence and limits. Mark unknown values explicitly. Omit serial numbers, personal paths, account names, raw logs and unique device identifiers. Follow the supervised procedure in [BETA_TESTING.md](BETA_TESTING.md).

### GPU fan control advice

On systems using amdgpu, System Harbour compares the running OverDrive setting with its saved driver option and the time SteamOS started. If the evidence is incomplete, the app cannot establish whether a restart is due. An enabled setting alone cannot establish that the selected card exposes an editable curve or that the fans respond.

### RAM access repair

The repair targets the AMD PIIX4 SMBus controller with PCI ID `1022:790b`, subsystem `1043:8877`, port 0 at `0b00`. It does not depend on a fixed Linux bus number. Unknown or mixed RAM kits and other adapters are outside the automatic repair scope. An access check alone cannot confirm that OpenRGB has detected each module or that the LEDs respond.

### Nuvoton channel identity

The [kernel NCT6775 driver reference](https://docs.kernel.org/hwmon/nct6775.html) lists multiple chips under each of the nct6798 and nct6799 names. The [hwmon interface](https://docs.kernel.org/hwmon/sysfs-interface.html) distinguishes an output's electrical mode from its control policy. The app reports DC or PWM only when the corresponding mode file provides a recognised value. Physical header assignment depends on the board and firmware. No motherboard header is qualified for writes in this development build.

### RGB Studio in the working tree

The [pinned OpenRGB Python package](https://pypi.org/project/openrgb-python/0.3.8/) and its [device colour API](https://openrgb-python.readthedocs.io/en/latest/pages/api.html) support a list of colours. System Harbour limits experimental individual LED requests to an explicitly reviewed single SDK device reporting a unique Static, Direct, Fixed or Solid PER_LED mode, 1–256 LEDs and a callable batch method. It checks identity and size again after selecting the mode. A changed layout can leave a mode selected with no colours sent. Verify LEDs visually. No zone resizing, firmware writes or persistent SDK mode saves are requested. Controller ports use liquidctl channel effects. Kraken LCD is separate. Lighting profiles and portable presets contain no per-LED command. Native device animations may differ in timing or ignore brightness. A group submits compatible commands together without guaranteeing phase synchronisation. Physical appearance, DIMM order and recovery are unverified.

### Kraken LCD Studio in the working tree

The [NZXT Kraken Elite 2023 specification](https://support.nzxt.com/hc/en-us/articles/47357851031579-Kraken-Elite-2023-Specs) lists 640 × 640 pixels. The desktop composer uses that size and existing samples. Desktop animation and refresh are separate from device uploads. No supported continuous frame rate over USB has been established. FPS is unavailable unless a measured source provides it. A staged snapshot freezes the displayed values, including the clock. The native coolant screen remains in the display controls.

The experimental Elite repair in lcd_repair.py checks the named device, firmware 1.1.0 and liquidctl 1.16.0. Its allocator checks all 16 records against a 24,320 KiB address range. Source files are limited to 5 MiB. The optional GIF optimisation path checks up to 300 source frames and limits the output to 12 MiB. The limits describe software checks. Confirm usable capacity, display rotation, transfer latency, polling interference, playback, brightness including zero and reconnect behaviour separately on the physical unit. Check for an acknowledged matching slot before relying on GIF reuse. Never repeat uploads to probe a blank screen. Use the documented troubleshooting and idle recovery procedure.

### Motherboard temperatures

The manual motherboard snapshot uses [Linux sensor attributes](https://docs.kernel.org/hwmon/sysfs-interface.html) on recognised Nuvoton drivers. Unmapped readings have no verified correspondence with physical headers. The [NCT6775 driver notes](https://docs.kernel.org/hwmon/nct6775.html) describe floating CPUTIN readings on some boards. System Harbour excludes CPUTIN and faulted channels from displayed temperatures. These inputs cannot be selected for cooling control.
