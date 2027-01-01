"""Explicit per-user updates and snapshot recovery. Never run a downloaded installer."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import tempfile
import threading

from cooler_adapters import VERSION
from desktop_preferences import atomic_text
import github_releases
import maintenance
from update_package import read_snapshot, unpack_verified


RESULTS = {
    'installed': 'System Harbour updated to v' + VERSION + '. Your previous version was saved.',
    'unchanged': 'Installation cancelled or startup check failed. The original version was retained. Review cooling and local storage before retrying.',
    'repair': 'The update could not restore all files. Exit and reinstall from a known-good SteamOS ZIP.',
}
DEFAULT_PREFERENCES = {'automatic': False, 'channel': 'beta'}
SNAPSHOT_ERRORS = (ValueError, SyntaxError, TypeError, OSError, RecursionError, OverflowError)


def _valid_preferences(prefs):
    return (isinstance(prefs, dict) and set(prefs) == set(DEFAULT_PREFERENCES)
            and type(prefs['automatic']) is bool and prefs['channel'] in ('beta', 'stable'))


def preferences(controller, save=None):
    """Preferences are local, default off and independent of profiles and diagnostics."""
    config = getattr(controller, 'config', None)
    if not config:
        if save is not None:
            raise ValueError('Local update preferences are unavailable.')
        return DEFAULT_PREFERENCES.copy()
    path = config / 'updates.json'
    if save is not None:
        if not _valid_preferences(save):
            raise ValueError('Invalid update preferences.')
        if config.is_symlink() or path.is_symlink():
            raise ValueError('Cannot save preferences through a symbolic link.')
        atomic_text(path, json.dumps(save) + '\n')
        return save
    try:
        if not config.is_symlink() and maintenance.regular(path) and path.stat().st_size <= 1024:
            saved = json.loads(path.read_text(), object_pairs_hook=maintenance._unique_fields)
            if _valid_preferences(saved):
                return saved
    except (ValueError, OSError, RecursionError):
        pass
    return DEFAULT_PREFERENCES.copy()


def _rollback_files(config, name, selection):
    version, digest, files = read_snapshot(config, name, compile_sources=True)
    if selection != (version, digest) or not github_releases.is_newer(VERSION, version):
        raise ValueError('The snapshot changed. Review your rollback options again.')
    maintenance.check_profile_compatibility(config,version)
    return files


def probe_startup(dest, version):
    """After an approved install, test the real demo backend before releasing rollback copies."""
    with tempfile.TemporaryDirectory(prefix='system-harbour-probe-') as home:
        env = {'HOME': home, 'PATH': os.defpath, 'LANG': 'C.UTF-8'}
        cmd = [sys.executable, '-EsB', str(dest / 'controller.py'), '--demo', '--no-browser', '--no-auth']
        with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, cwd=home, env=env) as child:
            try:
                if not select.select([child.stdout], [], [], 12)[0]:
                    return False
                line = os.read(child.stdout.fileno(), 1024)
                match = re.fullmatch(rb'System Harbour: http://127\.0\.0\.1:(\d{1,5})/#([\w-]{32,128})\s*', line)
                if not match:
                    return False
                conn = http.client.HTTPConnection('127.0.0.1', int(match[1]), timeout=3)
                try:
                    conn.request('GET', '/api/version-changes', headers={'X-Controller-Token': match[2]})
                    response = conn.getresponse()
                    if response.status != 200:
                        return False
                    body = json.loads(response.read(1024 * 1024))
                    return isinstance(body, dict) and body.get('version') == version
                finally:
                    conn.close()
            finally:
                if child.poll() is None:
                    child.kill()


def require_idle(server):
    """Reading service state must not extend a watchdog lease or request authorisation."""
    import gpu_cooling as gpu
    c = server.controller
    if hasattr(server,'driver_preparation') and server.driver_preparation.state()['active']:
        raise ValueError('Wait for driver preparation to finish or cancel it first.')
    if not c.startup_done or not c.external_startup_done or c.pending_actions:
        raise ValueError('Wait for startup and hardware commands to finish.')
    if getattr(getattr(c,'fan_tests',None),'active',False):
        raise ValueError('Wait for the fan test and its recovery to finish.')
    if getattr(c,'_lcd_test',None):
        raise ValueError('Finish the Kraken screen test before restarting.')
    if getattr(getattr(c,'lights',None),'identify_job',None):
        raise ValueError('Finish or cancel the lighting test before restarting.')
    thermal = getattr(server, 'thermal_lighting', None)
    if thermal and thermal.state()['active']:
        raise ValueError('Stop the active temperature lighting session before restarting.')
    if c.radiator_boost.active or c.radiator_boost.recovery_ok is False:
        raise ValueError('Stop the CPU radiator test and verify cooling first.')
    if gpu.PERMANENT_SETUP_BUSY.is_set() or not gpu.CURVE_LOCK.acquire(blocking=False):
        raise ValueError('Wait for the GPU operation to finish.')
    try:
        if gpu._SESSION is not None and gpu._SESSION.poll() is None:
            raise ValueError('Stop supervised GPU cooling, then untick Remember administrator approval in Settings → Authorisation.')
        if gpu.systemwide_state() not in ('inactive', 'unsupported'):
            raise ValueError('Background GPU cooling is running or unconfirmed. Review Cooling and verify factory cooling first.')
    finally:
        gpu.CURVE_LOCK.release()


def _require_current_maintenance():
    if not callable(getattr(maintenance,'_sync_directory',None)):
        raise ValueError('This version requires the matching maintenance tool. Repair with the complete verified installer.')


def installed_paths():
    _require_current_maintenance()
    dest, config, _, _ = maintenance.paths()
    if dest.is_symlink() or config.is_symlink() or dest.resolve() != Path(__file__).resolve().parent:
        raise ValueError('Open the installed System Harbour application to install updates.')
    if not all(maintenance.regular(dest / name) for name in maintenance.FILES + maintenance.EXTRAS):
        raise ValueError('Incomplete installation. Repair it with the SteamOS installer first.')
    return dest, config


def replace_files(dest, config, staged, *, expected=None, probe_version=None):
    """Called after shutdown with the single-instance lock held. Keep rollback copies off the write path."""
    _require_current_maintenance()
    names = maintenance.FILES + maintenance.EXTRAS
    pending = dest / maintenance.INTERRUPTED
    if pending.is_symlink() or pending.exists():
        raise ValueError('An interrupted update needs recovery before another update.')
    if staged.is_symlink() or not staged.is_dir():
        raise ValueError('Invalid staging directory.')
    # Existing direct callers can still supply just a local staging folder.
    # Both update paths pass the hashes from the original approved contents.
    if expected is None:
        expected = {name: maintenance.digest(staged / name) for name in names}
    if set(expected) != set(names) or any(maintenance.digest(staged / n) != expected[n] for n in names):
        raise ValueError('Staged application files differ from the reviewed version.')
    snapshot = maintenance.snapshot(dest, config)
    if not snapshot:
        raise ValueError('Could not save the previous installation.')
    original = maintenance.read_manifest(snapshot)
    with tempfile.TemporaryDirectory(dir=dest, prefix='.previous-') as tmp:
        previous = Path(tmp)
        for name in names:
            old, new = dest / name, staged / name
            if (not maintenance.regular(old) or not maintenance.regular(new)
                    or maintenance.digest(old) != original.get(name)):
                raise ValueError('Application files changed during the update.')
            os.link(old, previous / name)
            # Invalidate timestamp-based Python caches for a same-second replacement.
            if name.endswith('.py') and int(old.stat().st_mtime) == int(new.stat().st_mtime):
                os.utime(new, (new.stat().st_atime, new.stat().st_mtime + 1))
            with new.open('rb') as stream:
                os.fsync(stream.fileno())
        # Leave a durable pointer if the process is killed between replacements.
        # Replace the startup guard last, including when rolling back to an older build.
        names = tuple(n for n in names if n != 'controller.py') + ('controller.py',)
        try:
            maintenance._mark_rollback(dest, snapshot)
        except OSError:
            return 'repair' if pending.exists() or pending.is_symlink() else 'unchanged'
        changed = []
        result = 'installed'
        try:
            for name in names:
                # An older final entry point can lack the startup guard.
                if name == 'controller.py':
                    maintenance._sync_directory(dest)
                changed.append(name)
                os.replace(staged / name, dest / name)
                if maintenance.digest(dest / name) != expected[name]:
                    raise ValueError('Application copy verification failed.')
            maintenance._sync_directory(dest)
            if any(maintenance.digest(dest / name) != expected[name] for name in names):
                raise ValueError('Installed application changed during replacement.')
            if probe_version and not probe_startup(dest, probe_version):
                raise ValueError('Application startup check failed.')
            if probe_version and any(maintenance.digest(dest / name) != expected[name] for name in names):
                raise ValueError('Installed application changed during startup check.')
        # Any failed switch or startup check must restore every already-replaced file.
        except Exception:
            restored = True
            for name in reversed(changed):
                try:
                    os.replace(previous / name, dest / name)
                except OSError:
                    restored = False
            try:
                maintenance._sync_directory(dest)
                if not restored or any(maintenance.digest(dest / name) != original[name] for name in names):
                    return 'repair'
            except (OSError, ValueError):
                return 'repair'
            result = 'unchanged'
        try:
            pending.unlink()
            maintenance._sync_directory(dest)
        except OSError:
            return 'repair'
    return result


class Updates:
    def __init__(self):
        self.lock = threading.Lock()
        self.gate = threading.Lock()
        self.requests = self.sequence = 0
        self.pending = False
        self.offer = self.payload = None
        self.automatic_checked = False
        self.snapshots = {}
        self.rollback_target = None

    def enter(self):
        with self.gate:
            if self.pending:
                return False
            self.requests += 1
            self.sequence += 1
            return True

    def leave(self):
        with self.gate:
            self.requests -= 1

    def handle(self, server, data):
        if server.controller.demo:
            raise ValueError('Application updates are disabled in demo mode.')
        if not self.lock.acquire(blocking=False):
            raise ValueError('An update request is already in progress.')
        try:
            return self._operation(server, data)
        finally:
            self.lock.release()

    def _operation(self, server, data):
        op = data.get('operation')
        if data == {'operation': 'preferences'}:
            return preferences(server.controller)
        if op == 'save_preferences' and set(data) == {'operation', 'automatic', 'channel'}:
            old = preferences(server.controller)
            saved = preferences(server.controller, {k: data[k] for k in DEFAULT_PREFERENCES})
            if old['channel'] != saved['channel']:
                self.offer = self.payload = None
            return saved
        if data in ({'operation': 'check'}, {'operation': 'auto_check'}):
            prefs = preferences(server.controller)
            if op == 'auto_check' and (not prefs['automatic'] or self.automatic_checked):
                return {'skipped': True, 'available': False}
            self.automatic_checked = True
            self.offer = self.payload = None
            self.offer = github_releases.check_release(VERSION, prefs['channel'])
            return self.offer
        if data == {'operation': 'snapshots'}:
            return self.list_snapshots()
        if op == 'rollback' and set(data) == {'operation', 'name', 'version', 'confirmed'}:
            name = data['name']
            selected = self.snapshots.get(name) if isinstance(name, str) else None
            if data['confirmed'] is not True or not selected or selected[0] != data['version']:
                raise ValueError('Review and confirm a compatible snapshot before rollback.')
            _, config = installed_paths()
            maintenance.require_revoked_gpu()
            _rollback_files(config, name, selected)
            return self.request_restart(server, (name, selected))
        fields = {'operation', 'version', 'sha256'}
        if op == 'install':
            fields.add('confirmed')
        if op not in ('download', 'install') or set(data) != fields:
            raise ValueError('Unknown update request.')
        offer = self.offer
        if (not offer or not offer['available'] or offer['version'] != data['version']
                or offer['sha256'] != data['sha256'] or not github_releases.is_newer(offer['version'], VERSION)):
            raise ValueError('The selected release changed. Check for updates again.')
        dest, _ = installed_paths()
        if op == 'download':
            self.payload = None
            payload = github_releases.download_release(offer)
            with tempfile.TemporaryDirectory(dir=dest, prefix='.check-') as tmp:
                unpack_verified(payload, offer['version'], offer['sha256'], Path(tmp))
            self.payload = payload
            checks = ('Publisher signature, package and SHA-256' if github_releases.requires_publisher(offer['version'])
                      else 'Package and SHA-256')
            return {'message': checks + ' verified. Ready to install.', 'ready': True}
        if data['confirmed'] is not True or self.payload is None:
            raise ValueError('Download, verify and approve the update first.')
        return self.request_restart(server)

    def list_snapshots(self):
        _, config = installed_paths()
        root = config / 'app-rollbacks'
        self.snapshots.clear()
        if root.is_symlink():
            raise ValueError('The snapshot folder must not be a symbolic link.')
        rows = []
        paths = sorted((p for p in root.glob('snapshot-*') if maintenance.SNAPSHOT_NAME.fullmatch(p.name)),
                       reverse=True)
        for path in paths[:20]:
            row = dict(name=path.name, created=int(path.name.rsplit('-', 1)[1]) // 10**9,
                       version='', compatible=False,
                       warning='Incomplete, incompatible or damaged snapshot. Use a known-good installer.')
            try:
                version, digest, files = read_snapshot(config, path.name)
                if github_releases.is_newer(version, '0.0.0'):
                    row['version'] = version
                    if not github_releases.is_newer(VERSION, version):
                        row['warning'] = 'Only earlier versions can be restored here.'
                    elif github_releases.is_newer('1.9.0-beta.38', version):
                        row['warning'] = 'Use the manual installer for this older version.'
                    elif set(files) != set(maintenance.FILES + maintenance.EXTRAS):
                        row['warning'] = 'Application file layout differs. Use the manual installer.'
                    else:
                        try:
                            maintenance.check_profile_compatibility(config,version)
                        except ValueError as exc:
                            row['warning']=str(exc)
                            rows.append(row)
                            continue
                        self.snapshots[path.name] = (version, digest)
                        row.update(compatible=True, warning='Profiles stay in place. Earlier versions may ignore newer settings.')
            except SNAPSHOT_ERRORS:
                pass
            rows.append(row)
        message = ('Review recent snapshots. Revoke permanent GPU authorisation before rollback.'
                   if rows else 'No saved application snapshots yet.')
        return {'snapshots': rows, 'message': message}

    def request_restart(self, server, rollback_target=None):
        with self.gate:
            sequence = self.sequence
            if self.requests != 1:
                raise ValueError('Another command is in progress. Wait for it to finish and retry.')
        require_idle(server)
        with self.gate:
            if self.sequence != sequence or self.pending:
                raise ValueError('Another command is in progress. Wait for it to finish and retry.')
            self.rollback_target = rollback_target
            self.pending = True
        if rollback_target:
            return {'restarting': True, 'message': 'Restoring the selected version and restarting System Harbour.'}
        return {'restarting': True, 'message': 'Installing System Harbour and restarting. You can close this window if it stays open.'}

    def finish(self, server, *, verify_launch=False):
        """Recheck idle state and bytes after shutdown. Only the installed app requests a demo launch."""
        if not self.pending:
            raise ValueError('Installation has not been confirmed.')
        try:
            for worker in (server.profiles, server.monitor):
                if worker.thread and worker.thread.is_alive():
                    return 'unchanged'
            require_idle(server)
            dest, config = installed_paths()
            with tempfile.TemporaryDirectory(dir=dest, prefix='.update-') as tmp:
                staged = Path(tmp)
                if self.rollback_target:
                    maintenance.require_revoked_gpu()
                    name, selected = self.rollback_target
                    version = selected[0]
                    files = _rollback_files(config, name, selected)
                    expected = {filename: hashlib.sha256(data).hexdigest() for filename, data in files.items()}
                    for filename, data in files.items():
                        (staged / filename).write_bytes(data)
                else:
                    version = self.offer['version']
                    expected = unpack_verified(self.payload, version, self.offer['sha256'], staged)
                return replace_files(dest, config, staged, expected=expected, probe_version=version if verify_launch else None)
        except SNAPSHOT_ERRORS:
            return 'unchanged'
