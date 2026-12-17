#!/usr/bin/env bash
set -euo pipefail
venv="$HOME/.local/share/nzxt-rgb-controller/window-venv"
python3 -m venv "$venv"
"$venv/bin/python" -m pip install 'PySide6>=6.8,<7'
"$venv/bin/python" -c 'from PySide6.QtWebEngineWidgets import QWebEngineView'
echo 'Standalone Qt window installed.'
