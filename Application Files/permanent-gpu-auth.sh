#!/bin/bash
# Explicit administrative setup; never run automatically.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
unset PYTHONPATH PYTHONHOME BASH_ENV ENV
[[ $EUID == 0 ]] || { echo 'Run this trusted System Harbour script with sudo.' >&2; exit 1; }
gui=false
if [[ $# == 2 && "$2" == --gui-confirmed ]]; then
    gui=true
    uid=${PKEXEC_UID:-}
elif [[ $# == 1 ]]; then
    uid=${SUDO_UID:-}
else
    echo "Usage: sudo /bin/bash $0 install|revoke" >&2; exit 1
fi
[[ "$1" == install || "$1" == revoke ]] || { echo 'Unknown setup operation.' >&2; exit 1; }
[[ "$uid" =~ ^[1-9][0-9]*$ ]] && /usr/bin/id "$uid" >/dev/null || { echo 'Run through the app administrator prompt or sudo from your normal desktop account.' >&2; exit 1; }
[[ -d /run/systemd/system ]] || { echo 'A running systemd system manager is required.' >&2; exit 1; }
dir=/var/lib/system-harbour-gpu
units=/etc/systemd/system
socket=system-harbour-gpu.socket
service=system-harbour-gpu@.service
# Validate the persistent destination and every resolved ancestor. Do not
# disable SteamOS read-only protection or follow a user-writable path as root.
/usr/bin/python3 -I - "$dir" "$units" <<'PYSAFE'
import os,stat,sys
from pathlib import Path
for name in sys.argv[1:]:
    p=Path(name)
    for node in (p,*p.parents):
        if not node.exists() and not node.is_symlink():
            if node==p: continue
            raise SystemExit('Missing privileged parent: '+str(node))
        if node==p and node.is_symlink(): raise SystemExit('Refusing symlink destination: '+str(node))
        for real in (node.resolve(),*node.resolve().parents):
            s=real.stat()
            if s.st_uid!=0 or s.st_mode & 0o022 or not stat.S_ISDIR(s.st_mode):
                raise SystemExit('Unsafe privileged directory: '+str(real))
PYSAFE
for f in "$units/$socket" "$units/$service" "$dir/gpu_cooling.py"; do
    if [[ -L "$f" || ( -e "$f" && ! -f "$f" ) ]]; then echo "Refusing unexpected privileged file: $f" >&2; exit 1; fi
    if [[ -e "$f" && $(/usr/bin/stat -c %u "$f") != 0 ]]; then echo "Refusing non-root-owned file: $f" >&2; exit 1; fi
done
state=$(/usr/bin/systemctl show nzxt-gpu-cooling-session.service --property=ActiveState --value)
[[ "$state" == inactive || "$state" == failed ]] || { echo 'Stop background GPU cooling and verify factory cooling first.' >&2; exit 1; }
if [[ "$gui" == false ]]; then
    echo 'Exit System Harbour completely (including tray), stop supervised tests, and verify factory GPU cooling before continuing.'
    read -r -p 'Type YES to confirm: ' answer
    [[ "$answer" == YES ]] || { echo 'Cancelled.'; exit 1; }
fi
# Serialize competing administrator setup requests, including manual recovery.
# The system run directory is root-controlled.
lock=/run/system-harbour-gpu-setup.lock
[[ ! -L "$lock" && ( ! -e "$lock" || ( -f "$lock" && $(/usr/bin/stat -c %u "$lock") == 0 ) ) ]] || { echo 'Unsafe setup lock.' >&2; exit 1; }
exec 9>"$lock"
/usr/bin/flock -n 9 || { echo 'Another authorisation setup request is running.' >&2; exit 1; }
# Stop accepting connections before upgrading/removing. Existing connections
# must finish recovery before the helper is replaced.
if [[ -e "$units/$socket" ]]; then
    /usr/bin/systemctl disable --now "$socket"
    /usr/bin/systemctl stop 'system-harbour-gpu@*.service'
fi
# A second local process might have started background cooling during approval.
state=$(/usr/bin/systemctl show nzxt-gpu-cooling-session.service --property=ActiveState --value)
[[ "$state" == inactive || "$state" == failed ]] || { echo 'Background cooling became active; stop it and verify factory cooling before retrying.' >&2; exit 1; }
if [[ "$1" == revoke ]]; then
    /usr/bin/rm -f -- "$units/$socket" "$units/$service" "$dir/gpu_cooling.py"
    /usr/bin/rmdir -- "$dir" 2>/dev/null || true
    /usr/bin/systemctl daemon-reload
    echo 'Permanent GPU authorisation revoked. Normal administrator prompts restored.'
    exit 0
fi
if [[ "$gui" == false ]]; then
    src="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
    [[ -f "$src/gpu_cooling.py" && ! -L "$src/gpu_cooling.py" ]] || { echo 'Missing bundled GPU helper.' >&2; exit 1; }
fi
/usr/bin/install -d -m 0755 -o root -g root "$dir"
# Stage with private temporary files in root-controlled directories.
helper=$(/usr/bin/mktemp "$dir/.helper.XXXXXX")
sock=$(/usr/bin/mktemp "$units/.sh-socket.XXXXXX")
svc=$(/usr/bin/mktemp "$units/.sh-service.XXXXXX")
trap '/usr/bin/rm -f -- "$helper" "$sock" "$svc"' EXIT
if [[ "$gui" == true ]]; then
    # The unprivileged controller captured the exact bundled helper before
    # requesting administrator approval; do not read a home-folder path as root.
    /usr/bin/cat > "$helper"
    [[ -s "$helper" && $(/usr/bin/stat -c %s "$helper") -le 1048576 ]] || { echo 'Invalid bundled GPU helper.' >&2; exit 1; }
    /usr/bin/chmod 0644 "$helper"
else
    /usr/bin/install -m 0644 -o root -g root "$src/gpu_cooling.py" "$helper"
fi
/usr/bin/python3 -I - "$helper" <<'PYCHECK'
import ast,sys
from pathlib import Path
p=Path(sys.argv[1]); ast.parse(p.read_text(),filename=str(p))
PYCHECK
cat > "$sock" <<EOF
[Unit]
Description=System Harbour GPU authorisation socket
[Socket]
ListenStream=/run/system-harbour-gpu.sock
SocketUser=$uid
SocketMode=0600
Accept=yes
MaxConnections=1
RemoveOnStop=yes
[Install]
WantedBy=sockets.target
EOF
cat > "$svc" <<EOF
[Unit]
Description=System Harbour bounded GPU authorisation session
CollectMode=inactive-or-failed
[Service]
Type=exec
User=root
Group=root
ExecStart=/usr/bin/python3 -I /var/lib/system-harbour-gpu/gpu_cooling.py --permanent-session $uid
StandardInput=socket
StandardOutput=socket
StandardError=journal
WorkingDirectory=/
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
RestrictAddressFamilies=AF_UNIX
TimeoutStopSec=90s
Restart=no
EOF
/usr/bin/chmod 0644 "$sock" "$svc"
/usr/bin/mv -Tf -- "$helper" "$dir/gpu_cooling.py"
/usr/bin/mv -Tf -- "$sock" "$units/$socket"
/usr/bin/mv -Tf -- "$svc" "$units/$service"
/usr/bin/systemctl daemon-reload
/usr/bin/systemctl enable --now "$socket"
/usr/bin/systemctl is-active --quiet "$socket"
echo 'Permanent GPU authorisation installed for your account. Check Settings → Authorisation.'
echo 'This authorises GPU commands only. No cooling is started at boot; existing supervision and recovery limits still apply.'
