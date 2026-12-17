#!/usr/bin/env bash
set -euo pipefail
base="$HOME/.local/share/nzxt-rgb-controller"
mkdir -p "$base"
printf 'Install/repair OpenRGB SDK bridge in your home folder? Internet required. No sudo. [y/N] '
read -r answer
[[ "$answer" =~ ^[yY]$ ]] || exit 0
python3 -m venv "$base/openrgb-venv"
"$base/openrgb-venv/bin/python" -m pip install --upgrade openrgb-python
"$base/openrgb-venv/bin/python" -c 'from openrgb import OpenRGBClient; from openrgb.utils import RGBColor; print("SDK bridge ready")'
if [[ -x "$base/OpenRGB.AppImage" ]] || command -v openrgb >/dev/null; then
  echo 'OpenRGB executable found.'
else
  echo 'Download the official Linux AppImage for your architecture from https://openrgb.org/releases.html.'
  echo 'Enter the full path to that downloaded file (or press Enter to finish bridge setup only).'
  printf 'AppImage path: '; read -r image
  if [[ -n "$image" ]]; then
    image="${image/#\~/$HOME}"
    [[ -f "$image" && "$image" == *.AppImage ]] || { echo 'Not an AppImage file.' >&2; exit 1; }
    printf 'Import this trusted official AppImage: %s ? [y/N] ' "$image"; read -r answer
    [[ "$answer" =~ ^[yY]$ ]] || exit 0
    install -m 700 -- "$image" "$base/OpenRGB.AppImage"
    echo 'OpenRGB imported into the controller home folder.'
  fi
fi
echo 'Return to the controller: Configure detectors, disable NZXT, save and close, then Start backend & scan.'
