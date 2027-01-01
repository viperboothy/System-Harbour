#!/usr/bin/env bash
set -euo pipefail
base="$HOME/.local/share/nzxt-rgb-controller"
printf 'Install/repair OpenRGB SDK bridge in your home folder? Internet required. No sudo. [y/N] '
read -r answer
[[ "$answer" =~ ^[yY]$ ]] || exit 0
python3 -IB "$(dirname -- "$0")/rgb_install.py" --prepare-optional sdk
if [[ -x "$base/OpenRGB.AppImage" ]] || command -v openrgb >/dev/null; then
  echo 'OpenRGB executable found.'
else
  echo 'Download the official Linux AppImage for your architecture from https://openrgb.org/releases.html.'
  echo 'Enter the full path to that downloaded file (or press Enter to finish bridge setup only).'
  printf 'AppImage path: '; read -r image
  if [[ -n "$image" ]]; then
    image="${image/#\~/$HOME}"
    [[ -f "$image" && "$image" == *.AppImage ]] || { echo 'Not an AppImage file.' >&2; exit 1; }
    echo 'Manual import checks file structure only. Verify the source and that the file matches your architecture before continuing.'
    printf 'Import the AppImage you selected and trust? [y/N] '; read -r answer
    [[ "$answer" =~ ^[yY]$ ]] || exit 0
    python3 -IB "$(dirname -- "$0")/rgb_install.py" --import-approved-image "$image"
    echo 'OpenRGB imported into the controller home folder.'
  fi
fi
echo 'Return to the controller: Configure detectors, disable NZXT, save and close, then Start backend & scan.'
