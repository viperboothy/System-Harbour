#!/usr/bin/env bash
set -euo pipefail
kind="${1:-}"; binary="${2:-}"
confirm(){ read -r -p "$1 [y/N] " answer; [[ "$answer" =~ ^[yY]([eE][sS])?$ ]]; }
case "$kind" in
 install|update)
  if [[ "$EUID" == 0 ]]; then echo 'Open setup from your desktop account without sudo.' >&2; exit 1; fi
  script_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
  if [[ "$kind" == install ]] && [[ -n "$binary" && -x "$binary" ]]; then
    if /usr/bin/python3 -IB "$script_dir/rgb_install.py" --check-smbus "$binary"; then
      echo 'Existing liquidctl passed the module check. Use Update liquidctl to stage a fresh environment.'
      exit 0
    fi
  fi
  if /usr/bin/python3 -IB -c 'import platform,sys; sys.exit(0 if sys.version_info[:2]==(3,14) and platform.machine()=="x86_64" and platform.freedesktop_os_release().get("ID")=="steamos" else 1)'; then
    echo 'Download verified packages for liquidctl 1.16.0 into a new private environment. Uses SteamOS SMBus and CRC modules. Your previous environment stays in place. No hardware commands.'
    confirm 'Prepare and select this environment for the next scan?' || exit 0
    /usr/bin/python3 -IB "$script_dir/rgb_install.py" --setup-liquidctl
  else
    dest="$HOME/.local/share/nzxt-rgb-controller/venv"
    echo "Standard Python setup. Install liquidctl 1.16.0 from PyPI into $dest (internet required, no sudo). This platform may need additional build dependencies."
    confirm 'Proceed?' || exit 0
    python3 -IB "$script_dir/rgb_install.py" --prepare-optional generic
  fi
  ;;
 previous)
  echo 'Stop cooling tests and verify factory cooling. The next scan will use a previous liquidctl installation if available. Older versions may have no working driver.'
  confirm 'Return to legacy liquidctl detection and keep the managed environment on disk?' || exit 0
  /usr/bin/python3 -IB "$(dirname -- "$0")/rgb_install.py" --previous-liquidctl
  ;;
 aliases)
  [[ -n "$binary" && -x "$binary" ]] || { echo 'Liquidctl missing. Install first.'; exit 1; }
  echo 'Add or replace the effective nzxt-rgb and nzxt-kraken aliases in ~/.bashrc. Existing content is backed up; aliases are optional for the application.'
  confirm 'Proceed?' || exit 0
  python3 -IB - "$binary" "${3:-RGB Controller}" "${4:-Kraken}" <<'PY2'
import os,pathlib,sys,shlex,stat,tempfile
p=pathlib.Path.home()/'.bashrc'
if any(not arg.isprintable() for arg in sys.argv[1:]):
    raise SystemExit('Review the selected device names before setting up aliases.')
addition='\n# NZXT Controller aliases\n'
for n,m in [('nzxt-rgb',sys.argv[2]),('nzxt-kraken',sys.argv[3])]:
    addition+='alias '+n+'='+shlex.quote(shlex.join([sys.argv[1],'--match',m]))+'\n'
addition=addition.encode()
def stage(prefix,data,mode=0o600):
    fd,name=tempfile.mkstemp(prefix=prefix,dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data)
            f.flush()
            os.fchmod(f.fileno(),mode)
            os.fsync(f.fileno())
        return pathlib.Path(name)
    except BaseException:
        pathlib.Path(name).unlink(missing_ok=True)
        raise
try:
    original=b''
    before=None
    if p.exists() or p.is_symlink():
        before=p.lstat()
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or before.st_uid!=os.getuid()
                or before.st_mode & 0o7022 or not before.st_mode & 0o200 or before.st_size>8*1024*1024):
            raise SystemExit('Keep your existing Bash configuration. Set up optional aliases manually.')
        with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
            original=f.read(before.st_size+1)
        if len(original)!=before.st_size:raise SystemExit('Bash configuration changed. Review before retrying.')
        if original.endswith(addition):
            print('Aliases are already saved.')
            raise SystemExit(0)
        stage('.bashrc.nzxt-backup-',original)
    updated=stage('.bashrc.nzxt-pending-',original+addition,before.st_mode&0o777 if before else 0o600)
    try:
        if before is None:os.link(updated,p,follow_symlinks=False)
        else:
            current=p.lstat()
            if not os.path.samestat(before,current) or before.st_ctime_ns!=current.st_ctime_ns:
                raise SystemExit('Bash configuration changed. Review before retrying.')
            os.replace(updated,p)
    finally:updated.unlink(missing_ok=True)
except OSError:
    raise SystemExit('Could not save aliases. Check free space and your Bash configuration.')
print('Aliases saved. Open a new Bash terminal or run source ~/.bashrc.')
PY2
  ;;
 permissions)
  echo 'Install upstream liquidctl udev rules in /etc/udev/rules.d/71-liquidctl.rules. This grants local access to supported devices according to the upstream rules. Requires sudo and internet; no passwordless sudo configuration.'
  confirm 'Download rules for review?' || exit 0
  tmp=$(mktemp); trap 'rm -f "$tmp"' EXIT
  curl -fLsS --proto '=https' --max-time 60 'https://raw.githubusercontent.com/liquidctl/liquidctl/0825fc42ade3e77a559bdbb5758ec2a8e2d67ad6/extra/linux/71-liquidctl.rules' -o "$tmp"
  printf '%s  %s\n' '0368d069b707328e2b260191b0a37a55c56ffe134ca58960ffb174da5a5d9196' "$tmp" | sha256sum --check --status || { echo 'USB rule integrity check failed.' >&2; exit 1; }
  cat "$tmp"
  echo 'Review these upstream rules. Existing local rules will not be overwritten.'
  confirm 'Install these rules?' || exit 0
  rule=/etc/udev/rules.d/71-liquidctl.rules
  if [[ -L "$rule" ]] || ! sudo test ! -e "$rule"; then
    echo 'Could not confirm an empty destination. Existing rules kept. Review permissions and rules manually.' >&2
    exit 1
  fi
  sudo install -m 0644 "$tmp" /etc/udev/rules.d/71-liquidctl.rules
  sudo udevadm control --reload-rules
  echo 'Rules installed. Reboot or safely reconnect the device before scanning. Do not disconnect a running AIO pump.'
  ;;
 *) echo 'Usage: setup.sh install|update|previous|aliases|permissions [liquidctl path]'; exit 2;;
esac
echo 'Return to the controller and select Scan hardware / Check installation.'
