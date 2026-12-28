#!/usr/bin/env bash
set -euo pipefail
src="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
dest="$HOME/.local/share/nzxt-rgb-controller"
bin="$HOME/.local/bin/nzxt-rgb-controller"
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
command -v python3 >/dev/null || { echo 'Python 3 is required.' >&2; exit 1; }
cli="${1:-}"
if [[ -n "$cli" && ( "$cli" != /* || ! -x "$cli" || ! -f "$cli" ) ]]; then
  echo 'Pass the full path to an executable nzxt-rgb file (not an alias/function).' >&2; exit 1
fi
# Validate all bundled files before changing an installed copy. No hardware access.
python3 - "$src" desktop_preferences.py driver_setup.py game_profiles.py gpu_cooling.py desktop_window.py install-window.sh lcd_repair.py controller.py cooling_tools.py portable.py external_rgb.py ram_access.py hardware_inventory.py hardware_capabilities.py cooler_adapters.py system_monitor.py reliability.py beta_features.py storage_health.py storage_history.py BETA_TESTING.md managed_rgb.py rgb_install.py rgb_sdk.py openrgb_setup.sh setup.sh interface.html README.md icon.svg maintenance.py app_updates.py github_releases.py update_package.py RELEASE_READINESS.md COMPATIBILITY.md PRIVACY.md BUG_REPORT.md THIRD_PARTY.md permanent-gpu-auth.sh <<'PYINSTALL'
import ast, sys
from pathlib import Path
root=Path(sys.argv[1])
for name in sys.argv[2:]:
    path=root/name
    if not path.is_file() or path.is_symlink() or path.stat().st_size==0:
        raise SystemExit('Incomplete package: '+name)
    if path.suffix=='.py': ast.parse(path.read_text(encoding='utf-8'),filename=name)
PYINSTALL
# Coordinate with the real controller's existing single-instance lock.
config="${XDG_CONFIG_HOME:-$HOME/.config}/nzxt-rgb-controller"
if [[ -L "$config" || -L "$config/desktop-instance.lock" ]]; then
  echo 'Refusing symlink configuration or lock.' >&2; exit 1
fi
mkdir -p "$config"
if command -v flock >/dev/null; then
  exec 9>>"$config/desktop-instance.lock"
  flock -n 9 || { echo 'System Harbour is running. Exit the application (including its tray icon) before installing.' >&2; exit 1; }
else
  echo 'flock is unavailable; close all System Harbour windows and services before updating.' >&2
fi
if [[ -L "$dest" || -L "$config" || -L "$bin" || -L "$apps/nzxt-rgb-controller.desktop" || -L "$HOME/.local/bin/system-harbour-maintenance" ]]; then
  echo 'Refusing symlink installation target.' >&2; exit 1
fi
python3 "$src/maintenance.py" snapshot
mkdir -p "$dest" "$(dirname "$bin")" "$apps"
for target in "$dest"/*; do
  if [[ -L "$target" ]]; then echo 'Refusing symlink application file.' >&2; exit 1; fi
done
install -m 644 "$src/desktop_preferences.py" "$src/driver_setup.py" "$src/game_profiles.py" "$src/gpu_cooling.py" "$src/desktop_window.py" "$src/install-window.sh" "$src/lcd_repair.py" "$src/controller.py" "$src/cooling_tools.py" "$src/portable.py" "$src/external_rgb.py" "$src/ram_access.py" "$src/hardware_inventory.py" "$src/hardware_capabilities.py" "$src/cooler_adapters.py" "$src/system_monitor.py" "$src/reliability.py" "$src/beta_features.py" "$src/storage_health.py" "$src/storage_history.py" "$src/BETA_TESTING.md" "$src/managed_rgb.py" "$src/rgb_install.py" "$src/rgb_sdk.py" "$src/openrgb_setup.sh" "$src/setup.sh" "$src/interface.html" "$src/README.md" "$src/icon.svg" "$src/maintenance.py" "$src/app_updates.py" "$src/github_releases.py" "$src/update_package.py" "$src/RELEASE_READINESS.md" "$src/COMPATIBILITY.md" "$src/PRIVACY.md" "$src/BUG_REPORT.md" "$src/THIRD_PARTY.md" "$src/permanent-gpu-auth.sh" "$dest/"
# Quote paths safely for a Bash launcher, including usernames with spaces.
{
  printf '#!/usr/bin/env bash\n'
  printf 'export PATH="$HOME/.local/bin:$HOME/bin:/usr/local/bin:$PATH"\n'
  printf 'exec python3 %q' "$dest/controller.py"
  if [[ -n "$cli" ]]; then printf ' --cli %q' "$cli"; fi
  printf ' "$@"\n'
} > "$bin"
chmod 755 "$bin"
{
  printf '#!/usr/bin/env bash\n'
  printf 'exec python3 %q "$@"\n' "$dest/maintenance.py"
} > "$HOME/.local/bin/system-harbour-maintenance"
chmod 755 "$HOME/.local/bin/system-harbour-maintenance"
# The desktop-entry Exec field supports double-quoted absolute paths.
python3 - "$bin" "$dest/icon.svg" "$apps/nzxt-rgb-controller.desktop" <<'PY'
import sys
from pathlib import Path
launcher, icon, output = sys.argv[1:]
quoted = launcher.replace('\\', '\\\\').replace('"', '\\"').replace('`', '\\`').replace('$','\\$').replace('%','%%')
Path(output).write_text('[Desktop Entry]\nType=Application\nName=System Harbour\nComment=Unified Linux hardware management\nExec="'+quoted+'"\nIcon='+icon+'\nTerminal=false\nCategories=Utility;Settings;\n')
PY
# Retire the bundled benchmark after snapshotting the previous installation.
if [[ -f "$dest/benchmark_demo.py" ]]; then
  unlink "$dest/benchmark_demo.py"
fi
# Only clear a failed-update guard after the entire install has succeeded.
rm -f -- "$dest/.system-harbour-update-pending"
printf 'Installed. Open System Harbour from the application menu, or run:\n  %s\n' "$bin"
echo 'Open the controller for automatic startup. Manual diagnostics are available if setup needs attention.'
