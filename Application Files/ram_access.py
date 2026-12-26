"""One optional SteamOS uaccess rule. No I2C opens, probes or lighting commands.

The privileged entry point is self-contained. It accepts just install/remove,
never a device, filename, rule, user ID or command supplied by the UI.
"""
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

SYSFS = Path('/sys/class/i2c-dev')
DEV = Path('/dev')
RULE_PATH = Path('/etc/udev/rules.d/70-system-harbour-ram.rules')
ADAPTER = 'SMBus PIIX4 adapter port 0 at 0b00'
PCI = {'vendor': '0x1022', 'device': '0x790b',
       'subsystem_vendor': '0x1043', 'subsystem_device': '0x8877'}
RULE = ('# Managed by System Harbour for RAM lighting on the ASUS B850I NEO\n'
        'SUBSYSTEM=="i2c-dev", KERNEL=="i2c-[0-9]*", ATTR{name}=="' + ADAPTER + '", '
        + ''.join('ATTRS{' + k + '}=="' + v + '", ' for k, v in PCI.items())
        + 'TAG+="uaccess"\n').encode()
DETECTOR = 'ENE SMBus DRAM'
PART = 'TMXSAL1660830KWK'


def parse_ram(text):
    rows=[]
    for block in re.split(r'(?m)^Handle\s+',text):
        if not re.search(r'(?m)^Memory Device\s*$',block): continue
        fields=dict((k.strip(),v.strip()) for k,v in re.findall(r'(?m)^\s+(Size|Manufacturer|Part Number|Locator|Type):\s*([^\n]+)',block))
        if not fields.get('Size') or fields['Size'].lower() in ('no module installed','0 mb','0 gb','not installed'): continue
        rows.append({k:fields.get(k,'Unknown') for k in ('Locator','Size','Manufacturer','Part Number','Type')})
    return rows


def supported_kit(rows):
    return bool(rows) and all(
        row.get('Part Number', '').strip().upper() == PART
        and re.search(r'(?<![a-z0-9])v[- ]?color(?![a-z0-9])', row.get('Manufacturer', ''), re.I)
        and row.get('Type', '').strip().upper() == 'DDR5'
        for row in rows)


def _read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ''


def find_adapter():
    """Match metadata on one PCI parent, then cross-check the device number."""
    matches = []
    for entry in SYSFS.glob('i2c-*'):
        if not re.fullmatch(r'i2c-[0-9]+', entry.name) or _read(entry/'name') != ADAPTER:
            continue
        parent = (entry/'device').resolve().parent
        if all(_read(parent/key) == value for key, value in PCI.items()):
            matches.append(entry)
    if len(matches) != 1:
        return None
    entry = matches[0]
    try:
        node = (DEV/entry.name).lstat()
    except OSError:
        return None
    number = '89:' + entry.name[4:]
    if (stat.S_ISCHR(node.st_mode) and _read(entry/'dev') == number
            and f'{os.major(node.st_rdev)}:{os.minor(node.st_rdev)}' == number):
        return entry
    return None


def rule_state():
    try:
        info = RULE_PATH.lstat()
    except FileNotFoundError:
        return 'absent'
    except OSError:
        return 'conflict'
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022
            or info.st_nlink != 1 or info.st_size != len(RULE)):
        return 'conflict'
    try:
        return 'installed' if RULE_PATH.read_bytes() == RULE else 'conflict'
    except OSError:
        return 'conflict'


def status(rows):
    """Unprivileged inventory, including removal after a hardware change."""
    state = rule_state()
    adapter = find_adapter() if supported_kit(rows) else None
    if not adapter and state == 'absent':
        return None
    accessible = bool(adapter and os.access(DEV/adapter.name, os.R_OK | os.W_OK))
    if state == 'conflict':
        message = 'A different or unsafe RAM rule exists. System Harbour will leave it untouched.'
    elif not adapter:
        message = 'RAM access rule installed. The supported kit and adapter could not both be confirmed.'
    elif not accessible:
        message = 'RAM lighting needs read and write access to the motherboard SMBus. Use Repair RAM RGB in Settings → Lighting.'
    elif state == 'installed':
        message = 'RAM access rule installed. The motherboard SMBus is accessible.'
    else:
        message = 'RAM access is available now. System Harbour has no persistent rule installed.'
    return dict(rule=state, supported=bool(adapter), accessible=accessible, message=message)


def _run(*args):
    result = subprocess.run(list(args), stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, timeout=15, env={'PATH': '/usr/bin', 'LC_ALL': 'C'})
    if result.returncode:
        raise ValueError(Path(args[0]).name + ' failed. Check the RAM access status before retrying.')
    return result.stdout


def _write_rule():
    # Link a complete file without replacing an existing rule, even on a race.
    with tempfile.NamedTemporaryFile(dir=RULE_PATH.parent, prefix='.system-harbour-') as tmp:
        tmp.write(RULE)
        tmp.flush()
        os.fchmod(tmp.fileno(), 0o644)
        os.fsync(tmp.fileno())
        os.link(tmp.name, RULE_PATH)


def _change(operation):
    if operation not in ('install', 'remove') or os.geteuid() != 0:
        raise ValueError('Administrator approval required for RAM access.')
    for directory in RULE_PATH.parents:
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError('Unsafe udev directory. No rule changed.')
    state = rule_state()
    if state == 'conflict':
        raise ValueError('Refusing to change an unrecognised RAM rule.')
    if operation == 'remove':
        if state == 'installed':
            RULE_PATH.unlink()
        _run('/usr/bin/udevadm', 'control', '--reload-rules')
        return
    # Recheck live SMBIOS under the same grant. Never trust a stale inventory cache.
    rows = parse_ram(_run('/usr/bin/dmidecode', '--type', '17'))
    adapter = find_adapter()
    if not adapter or not supported_kit(rows):
        raise ValueError('The live RAM or motherboard match changed. No rule installed.')
    if state == 'absent':
        _write_rule()
    try:
        _run('/usr/bin/udevadm', 'control', '--reload-rules')
        _run('/usr/bin/udevadm', 'trigger', '--action=change', '--settle', str(adapter))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        if state == 'absent' and rule_state() == 'installed':
            RULE_PATH.unlink()
            _run('/usr/bin/udevadm', 'control', '--reload-rules')
        raise


def request(operation, rows):
    current = status(rows)
    if operation not in ('install', 'remove') or not current or current['rule'] == 'conflict':
        raise ValueError('RAM access repair is unavailable. Check the hardware inventory.')
    if operation == 'install' and not current['supported']:
        raise ValueError('No supported RAM and motherboard match. No rule changed.')
    if operation == 'remove' and current['rule'] != 'installed':
        raise ValueError('No System Harbour RAM rule to remove.')
    # Snapshot the bundled code before the graphical prompt. No shell or user imports.
    code = Path(__file__).read_text(encoding='utf-8')
    try:
        result = subprocess.run(['/usr/bin/pkexec', '--disable-internal-agent', '/usr/bin/python3', '-I', '-S', '-c', code, operation],
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=180)
    except subprocess.TimeoutExpired:
        raise ValueError('RAM access approval timed out. Check the rule status before retrying.')
    if result.returncode == 126:
        raise ValueError('RAM access approval cancelled.')
    if result.returncode:
        raise ValueError((result.stdout or result.stderr or 'RAM access approval cancelled.').strip()[:500])
    if operation == 'remove':
        if rule_state() != 'absent':
            raise ValueError('Could not confirm removal of the RAM access rule.')
        return 'RAM rule removed. Restart to clear existing access. Other permissions are unchanged.'
    updated = status(rows)
    if not updated or updated['rule'] != 'installed' or not updated['accessible']:
        raise ValueError('RAM access is still unavailable. Check the rule status and restart SteamOS before retrying. No scan started.')
    return 'RAM access rule installed and read/write access confirmed. Saved lighting is unchanged.'


if __name__ == '__main__':
    try:
        _change(sys.argv[1] if len(sys.argv) == 2 else None)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(str(error))
        sys.exit(1)
