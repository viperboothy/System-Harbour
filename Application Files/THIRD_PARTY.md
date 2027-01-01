# Third-party acknowledgements and review status

System Harbour builds on the work of the Python, Linux, SteamOS, KDE, liquidctl, OpenRGB, openrgb-python, PySide6 and Qt, Pillow, systemd, smartmontools, LACT, OpenSSH and browser communities. These projects retain their respective names and terms. This acknowledgement implies no affiliation. The application ZIP contains the project files and launchers. Optional installers can obtain third-party software separately.

## Inputs for the SteamOS Python 3.14 driver

The x86-64 installation path checks the named file, size and SHA-256 recorded in `rgb_install.py`. It builds with the local verified inputs and runs dependency and import checks before the new environment can be selected. The versions below describe the proposed inputs. They are separate from the versions already installed on your PC.

| Component | Pinned version | Use |
| --- | --- | --- |
| pip | 26.3.1 | Isolated package installation |
| setuptools | 84.2.1 | Build tools |
| packaging | 26.4 | Package metadata and versions |
| wheel | 0.48.0 | Local builds |
| liquidctl | 1.16.0 | Optional device commands and in-process Kraken repair |
| hidapi | 0.16.0 | HID bindings |
| docopt | 0.6.2 | Command-line parsing, built from a source archive |
| colorlog | 6.12.0 | Logging |
| pyusb | 1.3.1 | USB bindings |
| pillow | 13.0.0 | Image support |
| openrgb-python | 0.3.8 | Separate optional SDK environment with a pinned wheel hash |

The SteamOS driver also uses the system's SMBus bindings and crcmod 1.7. Their actual distribution files and versions need to be checked on each reference OS. The SDK environment is separate from the driver. A file digest alone cannot establish redistribution rights or the identity of a publisher.

## Other inputs

- The automatic x86-64 OpenRGB 1.1 AppImage download from Codeberg uses a pinned SHA-256. A local AppImage imported in the terminal is chosen by the user. Its structural checks cannot verify its origin.
- Optional USB rules are taken from the liquidctl source revision `0825fc42ade3e77a559bdbb5758ec2a8e2d67ad6` with a separate digest in `setup.sh`. Installation needs review and separate administrator consent.
- Generic Python setup requests liquidctl 1.16.0. Optional window setup requests PySide6 from 6.8 to below 7. These paths resolve additional dependencies during installation. Record the exact resolved set before qualification.
- Native tools and hardware drivers remain separate, including OpenRGB, systemd, Polkit, udev, smartctl, dmidecode, KDialog, X11 utilities and OpenSSH for the proposed 2.x verification path. The installed components and permissions vary by system.
- Development checks use Python, Node.js and optional Playwright and Chromium. No Decky companion ships with this build.

## Release review

The owner has not adopted a public project licence. Review source and binary distribution terms, notices, credits, in-process integrations, transitive and vendored libraries, native modules, source builds, firmware access and installer behaviour before distribution. Keep this review open until the actual files and their provenance are recorded. See the [PyPI metadata interface](https://docs.pypi.org/api/json/), [Python core metadata specification](https://packaging.python.org/en/latest/specifications/core-metadata/) and [pip guidance for checked installation inputs](https://pip.pypa.io/en/stable/topics/secure-installs/).
