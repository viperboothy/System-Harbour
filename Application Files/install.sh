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
checked="$(
python3 -IB - "$src" desktop_preferences.py driver_setup.py game_profiles.py gpu_cooling.py desktop_window.py install-window.sh lcd_repair.py controller.py cooling_tools.py portable.py external_rgb.py ram_access.py hardware_inventory.py hardware_capabilities.py cooler_adapters.py system_monitor.py reliability.py beta_features.py storage_health.py storage_history.py BETA_TESTING.md managed_rgb.py rgb_install.py rgb_sdk.py openrgb_setup.sh setup.sh interface.html README.md icon.svg maintenance.py app_updates.py github_releases.py update_package.py RELEASE_READINESS.md COMPATIBILITY.md PRIVACY.md BUG_REPORT.md THIRD_PARTY.md permanent-gpu-auth.sh <<'PYINSTALL'
import ast, hashlib, json, sys
from pathlib import Path
root=Path(sys.argv[1])
manifest={}
for name in sys.argv[2:]:
    path=root/name
    if not path.is_file() or path.is_symlink() or not 0<path.stat().st_size<=16*1024*1024:
        raise SystemExit('Incomplete package: '+name)
    content=path.read_bytes()
    if path.suffix=='.py':
        tree=ast.parse(content.decode('utf-8'),filename=name)
        compile(tree,name,'exec',dont_inherit=True)
    manifest[name]=hashlib.sha256(content).hexdigest()
sys.path.insert(0,str(root))
from update_package import _check_version
from maintenance import FILES, EXTRAS
if sorted(sys.argv[2:])!=sorted(FILES+EXTRAS):
    raise SystemExit('Inconsistent installer list. Use the complete SteamOS ZIP.')
_check_version({name:(root/name).read_bytes() for name in ('cooler_adapters.py','reliability.py','interface.html')})
print(json.dumps(manifest))
PYINSTALL
)"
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
  echo 'Cannot lock the installation. Check that flock is installed and try again.' >&2; exit 1
fi
if [[ -L "$dest" || -L "$config" || -L "$HOME/.local/bin" || -L "$apps" || -L "$bin" || -L "$apps/nzxt-rgb-controller.desktop" || -L "$HOME/.local/bin/system-harbour-maintenance" ]]; then
  echo 'Refusing symlink installation target.' >&2; exit 1
fi
mkdir -p "$dest" "$(dirname "$bin")" "$apps"
for target in "$dest"/*; do
  if [[ -L "$target" ]]; then echo 'Refusing symlink application file.' >&2; exit 1; fi
done
# Preserve an explicit driver path from the previous generated launcher.
# Parse the argument as data. Never source a launcher or execute it during setup.
cli="$(python3 -IB - "$bin" "$dest" "$apps/nzxt-rgb-controller.desktop" "$cli" <<'PYDRIVER'
from pathlib import Path
import shlex, sys
launcher, dest, entry = map(Path,sys.argv[1:4])
driver = sys.argv[4]
def shortcut(path):
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 65536:
        raise SystemExit('Unexpected launcher or desktop entry. Review it before installing.')
    return path.read_text().splitlines()
def arguments(path, message):
    lines=shortcut(path)
    try:
        return shlex.split(lines[-1])
    except ValueError:
        raise SystemExit(message)
if launcher.exists():
    message='Cannot recognise the previous driver launcher. Back it up and review the command before installing.'
    args=arguments(launcher,message)
    base=['exec','python3',str(dest/'controller.py')]
    if len(args)==6 and args[:4]==base+['--cli'] and args[5]=='$@' and Path(args[4]).is_absolute():
        if not driver:driver=args[4]
    elif args!=base+['$@']:
        raise SystemExit(message)
tool=launcher.with_name('system-harbour-maintenance')
if tool.exists():
    message='Unrecognised maintenance command. Review the existing file before installing.'
    if arguments(tool,message)!=['exec','python3',str(dest/'maintenance.py'),'$@']:
        raise SystemExit(message)
if entry.exists():
    lines=shortcut(entry)
    if 'Name=System Harbour' not in lines or not any(line.startswith('Exec=') and launcher.name in line for line in lines):
        raise SystemExit('Unrecognised desktop entry. Review the existing file before installing.')
if '\n' in driver or '\r' in driver:
    raise SystemExit('A driver path cannot contain a line break.')
print(driver)
PYDRIVER
)"
# Keep an interrupted upgrade recoverable. A trusted reinstall may replace
# incomplete files, but must not destroy the original marker during preflight.
pending="$dest/.system-harbour-update-pending"
if [[ -L "$pending" || ( -e "$pending" && ! -f "$pending" ) ]]; then
  echo 'Invalid update marker. Check the installation directory.' >&2; exit 1
fi
# Keep failed or short copies away from the running layout, including older
# launchers without an update guard. The temporary directory is private.
stage="$(mktemp -d -- "$dest/.install-XXXXXXXX")"
trap 'rm -rf -- "$stage"' EXIT
install -m 644 "$src/desktop_preferences.py" "$src/driver_setup.py" "$src/game_profiles.py" "$src/gpu_cooling.py" "$src/desktop_window.py" "$src/install-window.sh" "$src/lcd_repair.py" "$src/controller.py" "$src/cooling_tools.py" "$src/portable.py" "$src/external_rgb.py" "$src/ram_access.py" "$src/hardware_inventory.py" "$src/hardware_capabilities.py" "$src/cooler_adapters.py" "$src/system_monitor.py" "$src/reliability.py" "$src/beta_features.py" "$src/storage_health.py" "$src/storage_history.py" "$src/BETA_TESTING.md" "$src/managed_rgb.py" "$src/rgb_install.py" "$src/rgb_sdk.py" "$src/openrgb_setup.sh" "$src/setup.sh" "$src/interface.html" "$src/README.md" "$src/icon.svg" "$src/maintenance.py" "$src/app_updates.py" "$src/github_releases.py" "$src/update_package.py" "$src/RELEASE_READINESS.md" "$src/COMPATIBILITY.md" "$src/PRIVACY.md" "$src/BUG_REPORT.md" "$src/THIRD_PARTY.md" "$src/permanent-gpu-auth.sh" "$stage/"
python3 -IB - "$src" "$stage" "$checked" <<'PYSNAPSHOT'
import json,os,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import maintenance as m
from desktop_preferences import atomic_text
dest,config,*_=m.paths()
pending=dest/m.INTERRUPTED
stage=Path(sys.argv[2])
checked=json.loads(sys.argv[3])
if stage.parent!=dest or stage.is_symlink() or set(checked)!=set(m.FILES+m.EXTRAS):
    raise SystemExit('Unexpected installer staging directory or file list.')
for name,expected in checked.items():
    new,old=stage/name,dest/name
    if m.digest(new)!=expected or old.is_symlink() or (old.exists() and not m.regular(old)):
        raise SystemExit('Incomplete copy or unexpected target. Check '+name+' before retrying.')
    if name.endswith('.py') and old.exists():
        info=new.stat()
        if int(info.st_mtime)==int(old.stat().st_mtime):
            os.utime(new,(info.st_atime,info.st_mtime+1))
    with new.open('rb') as f:os.fsync(f.fileno())
if not pending.exists():
    before=m.snapshot(dest,config)
    atomic_text(pending,(before.name if before else 'fresh-install')+'\n')
    print(before or 'Fresh installation: no snapshot needed.')
if not m.regular(pending):raise SystemExit('Invalid recovery marker.')
m._sync_directory(dest)
# Install the startup guard before any other new module. Keep the current
# maintenance command available if another replacement later fails.
for name in dict.fromkeys(('controller.py','maintenance.py',*checked)):
    os.replace(stage/name,dest/name)
    if name=='controller.py':m._sync_directory(dest)
m._sync_directory(dest)
if any(m.digest(dest/n)!=digest for n,digest in checked.items()):
    raise SystemExit('Installed file verification failed. Recover or reinstall the application.')
PYSNAPSHOT
# Replace complete launchers and the desktop entry atomically, with the
# same path escaping as desktop startup. Do not copy old launcher commands.
python3 -IB - "$src" "$bin" "$dest" "$apps/nzxt-rgb-controller.desktop" "$cli" <<'PYLAUNCH'
from pathlib import Path
import shlex, sys
sys.path.insert(0,sys.argv[1])
from desktop_preferences import atomic_text, desktop_exec
launcher, dest, entry = map(Path,sys.argv[2:5])
driver = sys.argv[5]
header = '#!/usr/bin/env bash\n'
args = ['python3',str(dest / 'controller.py')]
if driver:
    args.extend(['--cli',driver])
atomic_text(launcher,header+'export PATH="$HOME/.local/bin:$HOME/bin:/usr/local/bin:$PATH"\nexec '+
            shlex.join(args)+' "$@"\n', mode=0o755)
atomic_text(launcher.with_name('system-harbour-maintenance'),
            header+'exec python3 '+shlex.quote(str(dest/'maintenance.py'))+' "$@"\n', mode=0o755)
icon = str(dest/'icon.svg').replace('\\','\\\\')
atomic_text(entry,'[Desktop Entry]\nType=Application\nName=System Harbour\nComment=Unified Linux hardware management\nExec='+
            desktop_exec(launcher)+'\nIcon='+icon+'\nTerminal=false\nCategories=Utility;Settings;\n',mode=0o644)
import maintenance
for folder in {launcher.parent,entry.parent}:maintenance._sync_directory(folder)
PYLAUNCH
# Retire the bundled benchmark after snapshotting the previous installation.
if [[ -f "$dest/benchmark_demo.py" ]]; then
  unlink "$dest/benchmark_demo.py"
fi
# Only clear a failed-update guard after the entire install has succeeded.
rm -f -- "$dest/.system-harbour-update-pending"
printf 'Installed. Open System Harbour from the application menu, or run:\n  %s\n' "$bin"
echo 'Open the controller for automatic startup. Manual diagnostics are available if setup needs attention.'
