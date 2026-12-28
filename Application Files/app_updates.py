"""Explicit, per-user updates. Never install into a checkout or run a downloaded installer."""
import os
from pathlib import Path
import tempfile
import threading

from cooler_adapters import VERSION
import github_releases
import maintenance
from update_package import unpack_verified


RESULTS = {
    'installed': 'System Harbour updated to v' + VERSION + '. Your previous version was saved.',
    'unchanged': 'Update cancelled. The previous version was retained. Check cooling and local storage before retrying.',
    'repair': 'The update could not restore all files. Exit and reinstall from a known-good SteamOS ZIP.',
}


def require_idle(server):
    """Reading service state must not extend a watchdog lease or request authorisation."""
    import gpu_cooling as gpu
    c = server.controller
    if not c.startup_done or not c.external_startup_done or c.pending_actions:
        raise ValueError('Wait for startup and hardware commands to finish.')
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


def installed_paths():
    dest, config, _, _ = maintenance.paths()
    if dest.is_symlink() or config.is_symlink() or dest.resolve() != Path(__file__).resolve().parent:
        raise ValueError('Open the installed System Harbour application to install updates.')
    if not all(maintenance.regular(dest / name) for name in maintenance.FILES + maintenance.EXTRAS):
        raise ValueError('Incomplete installation. Repair it with the SteamOS installer first.')
    return dest, config


def replace_files(dest, config, staged):
    """Called after shutdown with the single-instance lock held. Keep rollback copies off the write path."""
    names = maintenance.FILES + maintenance.EXTRAS
    if not maintenance.snapshot(dest, config):
        raise ValueError('Could not save the previous installation.')
    with tempfile.TemporaryDirectory(dir=dest, prefix='.previous-') as tmp:
        previous = Path(tmp)
        for name in names:
            old, new = dest / name, staged / name
            if not maintenance.regular(old) or not maintenance.regular(new):
                raise ValueError('Application files changed during the update.')
            os.link(old, previous / name)
            # Invalidate timestamp-based Python caches for a same-second replacement.
            if name.endswith('.py') and int(old.stat().st_mtime) == int(new.stat().st_mtime):
                os.utime(new, (new.stat().st_atime, new.stat().st_mtime + 1))
        changed = []
        try:
            for name in names:
                os.replace(staged / name, dest / name)
                changed.append(name)
        except OSError:
            restored = True
            for name in reversed(changed):
                try:
                    os.replace(previous / name, dest / name)
                except OSError:
                    restored = False
            return 'unchanged' if restored else 'repair'
    return 'installed'


class Updates:
    def __init__(self):
        self.lock = threading.Lock()
        self.gate = threading.Lock()
        self.requests = self.sequence = 0
        self.pending = False
        self.offer = self.payload = None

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
        if data == {'operation': 'check'}:
            self.offer = self.payload = None
            self.offer = github_releases.check_release(VERSION)
            return self.offer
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
            return {'message': 'Package and SHA-256 verified. Ready to install.', 'ready': True}
        if data['confirmed'] is not True or self.payload is None:
            raise ValueError('Download, verify and approve the update first.')
        with self.gate:
            sequence = self.sequence
            if self.requests != 1:
                raise ValueError('Another command is in progress. Wait for it to finish and retry.')
        require_idle(server)
        with self.gate:
            if self.sequence != sequence or self.pending:
                raise ValueError('Another command is in progress. Wait for it to finish and retry.')
            self.pending = True
        return {'restarting': True, 'message': 'Installing System Harbour and restarting. You can close this window if it stays open.'}

    def finish(self, server):
        """No network or firmware writes. Recheck conditions just before switching versions."""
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
                unpack_verified(self.payload, self.offer['version'], self.offer['sha256'], staged)
                return replace_files(dest, config, staged)
        except (ValueError, SyntaxError, TypeError, OSError):
            return 'unchanged'
