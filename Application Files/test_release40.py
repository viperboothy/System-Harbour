"""Interrupted updates and recording safeguards. Uses disposable homes and demo data."""
from pathlib import Path
import shutil
import tempfile
import subprocess
import unittest
from unittest.mock import patch
import app_updates
import maintenance
from system_monitor import save_session_report

class Recovery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.dest=self.root/'app'
        self.dest.mkdir()
        self.cfg=self.root/'cfg'
        self.cfg.mkdir()
        self.marker=self.dest/maintenance.INTERRUPTED
        for name in maintenance.FILES+maintenance.EXTRAS:
            shutil.copyfile(Path(__file__).with_name(name), self.dest/name)

    def test_interruption_recover_and_verify(self):
        staged=self.root/'staged'
        shutil.copytree(self.dest,staged)
        first=maintenance.FILES[0]
        (staged/first).write_text('pass')
        prior=maintenance.digest(self.dest/first)
        import os
        replace=os.replace
        def interrupt(src,dest):
            if Path(src)==staged/maintenance.FILES[1]: raise KeyboardInterrupt()
            return replace(src,dest)
        with patch('app_updates.os.replace',side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            app_updates.replace_files(self.dest,self.cfg,staged)
        self.assertTrue(self.marker.exists())
        self.assertNotEqual(prior,maintenance.digest(self.dest/first))
        # Only invoke the early refusal path in a temporary home with no GUI.
        with self.assertRaisesRegex(ValueError,'interrupted'):
            app_updates.replace_files(self.dest,self.cfg,staged)
        maintenance.recover_update(self.dest,self.cfg)
        self.assertFalse(self.marker.exists())
        self.assertEqual(prior,maintenance.digest(self.dest/first))

    def test_untrusted_or_changed_recovery_marker(self):
        self.marker.write_text('../bad')
        with self.assertRaises(ValueError):maintenance.recover_update(self.dest,self.cfg)
        snapshot=maintenance.snapshot(self.dest,self.cfg)
        self.marker.write_text(snapshot.name)
        (snapshot/'controller.py').write_text('pass')
        with self.assertRaises(ValueError):maintenance.recover_update(self.dest,self.cfg)
        self.assertTrue(self.marker.exists())

    def test_reject_redirected_reports(self):
        (self.cfg/'demo-session-reports').symlink_to(self.dest)
        with self.assertRaises(ValueError):
            save_session_report(self.cfg,dict(schema=1,samples=[],events=[],statistics={},demo=True),True)

    @unittest.skipUnless(shutil.which('node'),'Node required for UI tests')
    def test_recording_save_cancel_discard_and_errors(self):
        html=Path(__file__).with_name('interface.html').read_text()
        js=html[html.index('let savedRecording='):html.index('let telemetryTransportFailed')]
        cases="""
        let decision='cancel', ok=false, requests=0, sessionRecording=null, completedSession={id:1};
        const el={}, $=id=>el[id]??={}, api=async()=>{requests++;if(!ok)throw Error('full');return {path:'saved'}};
        const assert=require('node:assert/strict');
        """+js+"""
        recordingDecision=async()=>decision;
        (async()=>{
         const s={};
         assert.equal(await protectRecording(s),false);
         decision='discard';assert.equal(await protectRecording(s),true);
         assert.equal(completedSession.id,1);assert.equal(requests,0);
         decision='save';assert.equal(await protectRecording(s),false);
         ok=true;assert.equal(await protectRecording(s),true);
         decision='cancel';assert.equal(await protectRecording(s),true);assert.equal(requests,2);
         completedSession={id:2};assert.equal(await protectRecording(s),false);
         sessionRecording={};decision='discard';assert.equal(await protectRecording(s),false);
        })().catch(e=>{console.error(e);process.exitCode=1});
        """
        subprocess.run(['node','-e',cases],timeout=10,check=True)
        self.assertEqual(html.count('await protectRecording(status)'),2)
