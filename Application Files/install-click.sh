#!/usr/bin/env bash
set -u
src="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if bash "$src/install.sh"; then
  base="$HOME/.local/share/nzxt-rgb-controller"
  if command -v kdialog >/dev/null && [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]] &&
      { [[ -e "$base/.window-venv-installing" || -L "$base/.window-venv-installing" ]] ||
        ! "$base/window-venv/bin/python" -IB -c 'from PySide6.QtWebEngineWidgets import QWebEngineView' >/dev/null 2>&1; } &&
      ! python3 -c 'from PySide6.QtWebEngineWidgets import QWebEngineView' >/dev/null 2>&1; then
    if kdialog --title 'System Harbour' --yesno 'Install the standalone Qt desktop window? This downloads several hundred MB into your home folder. If skipped, an installed Chromium-based browser can open a dedicated app window (no browser tabs).'; then
      bash "$src/install-window.sh" || kdialog --error 'Qt window installation failed. A dedicated Chromium app window will be tried instead.' || true
    fi
  fi
  if command -v kdialog >/dev/null && [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then
    kdialog --title 'System Harbour' --msgbox 'Installation complete. Open Run System Harbour or search for System Harbour in your application menu.' || true
  elif [[ -t 0 ]]; then read -r -p 'Installation complete. Press Enter to close.' _; fi
else
  if command -v kdialog >/dev/null && [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then
    kdialog --title 'System Harbour' --error 'Installation failed. Check the terminal output.' || true
  fi
  if [[ -t 0 ]]; then read -r -p 'Installation failed. Press Enter to close.' _; fi
  exit 1
fi
