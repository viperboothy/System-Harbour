#!/usr/bin/env bash
set -euo pipefail
python3 -IB "$(dirname -- "$0")/rgb_install.py" --prepare-optional window
