#!/usr/bin/env bash
set -euo pipefail
kind="${1:-}"; binary="${2:-}"
confirm(){ read -r -p "$1 [y/N] " answer; [[ "$answer" =~ ^[yY]([eE][sS])?$ ]]; }
case "$kind" in
 install|update)
  if [[ "$kind" == install ]] && [[ -n "$binary" && -x "$binary" ]] && "$binary" --version; then echo 'Liquidctl already works. No installation required.'; exit 0; fi
  dest="$HOME/.local/share/nzxt-rgb-controller/venv"
  echo "Install liquidctl from PyPI into $dest (internet required; no sudo)."
  confirm 'Proceed?' || exit 0
  python3 -m venv "$dest"
  "$dest/bin/python" -m pip install --upgrade liquidctl
  "$dest/bin/liquidctl" --version
  ;;
 aliases)
  [[ -n "$binary" && -x "$binary" ]] || { echo 'Liquidctl missing. Install first.'; exit 1; }
  echo 'Add or replace the effective nzxt-rgb and nzxt-kraken aliases in ~/.bashrc. Existing content is backed up; aliases are optional for the application.'
  confirm 'Proceed?' || exit 0
  python3 - "$binary" "${3:-RGB Controller}" "${4:-Kraken}" <<'PY2'
import pathlib,sys,shlex,datetime,shutil
p=pathlib.Path.home()/'.bashrc'
if p.exists():
    shutil.copy2(p,p.with_name('.bashrc.nzxt-backup-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')))
with p.open('a') as f:
    f.write('\n# NZXT Controller aliases\n')
    for n,m in [('nzxt-rgb',sys.argv[2]),('nzxt-kraken',sys.argv[3])]:
        # The app uses direct user access, aliases retain the user's original sudo pattern.
        f.write('alias '+n+'='+shlex.quote(shlex.join(['sudo',sys.argv[1],'--match',m]))+'\n')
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
  if sudo test -e /etc/udev/rules.d/71-liquidctl.rules; then echo 'Rules already exist; no overwrite. Inspect existing rules manually.'; exit 1; fi
  sudo install -m 0644 "$tmp" /etc/udev/rules.d/71-liquidctl.rules
  sudo udevadm control --reload-rules
  echo 'Rules installed. Reboot or safely reconnect the device before scanning. Do not disconnect a running AIO pump.'
  ;;
 *) echo 'Usage: setup.sh install|update|aliases|permissions [liquidctl path]'; exit 2;;
esac
echo 'Return to the controller and select Scan hardware / Check installation.'
