#!/usr/bin/env bash
set -eu
launcher="$HOME/.local/bin/nzxt-rgb-controller"
if [[ ! -x "$launcher" ]]; then
  if command -v kdialog >/dev/null && [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then
    kdialog --title 'System Harbour' --error 'Please open Install System Harbour first.' || true
  else
    echo 'Please open Install System Harbour first.' >&2
    if [[ -t 0 ]]; then read -r -p 'Press Enter to close.' _; fi
  fi
  exit 1
fi
exec "$launcher" "$@"
