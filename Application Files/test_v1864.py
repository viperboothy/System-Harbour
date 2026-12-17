"""Permission hint policy and disabled-control hover affordance."""
from pathlib import Path
import subprocess, shutil, unittest
from test_v1859 import LayoutParser

HTML=Path(__file__).with_name('interface.html').read_text()
REASON=HTML[HTML.index('function authorisationReason('):HTML.index('(function installAuthorisationTooltips(')]
class AuthorisationTooltipTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_specific_approvals_and_clearing(self):
        code='''const assert=require('node:assert/strict');const nodes={};function $(id){return nodes[id]??={checked:false,value:''};}let supported=true;function masterCoolingState(){return {gpu:supported};}'''+REASON+'''
        assert.match(authorisationReason('gpuFanApply'),/authorise supervised GPU/);
        $('gpuFanConfirm').checked=true;
        assert.match(authorisationReason('gpuFanApply'),/remembered administrator/);
        assert.match(authorisationReason('gpuStaticApply'),/static fan testing/);
        $('staticTestConfirm').checked=true;assert.equal(authorisationReason('gpuStaticApply'),'');
        $('gpuRememberAdmin').checked=true;
        assert.equal(authorisationReason('gpuFanApply'),'');
        assert.match(authorisationReason('gpuSystemwideStart'),/background GPU/);
        assert.match(authorisationReason('masterCoolingApply'),/System-wide/);
        $('masterCoolingConfirm').checked=true;$('masterGPU').checked=true;$('gpuRememberAdmin').checked=false;
        assert.match(authorisationReason('masterCoolingApply'),/remembered administrator/);
        supported=false;assert.equal(authorisationReason('masterCoolingApply'),'');
        $('coolMode').value='stop';assert.match(authorisationReason('applyCooling'),/fan-stop/);
        $('stopConfirm').checked=true;assert.equal(authorisationReason('applyCooling'),'');
        $('coolMode').value='quiet';assert.match(authorisationReason('applyCooling'),/low-duty/);
        $('coolMode').value='normal';assert.equal(authorisationReason('applyCooling'),'');
        assert.match(authorisationReason('hubFanApply'),/case fans only/);
        $('hubConfirm').checked=true;assert.equal(authorisationReason('hubFanApply'),'');
        for(const id of ['fullSpeed','gpuStaticStop','gpuFactoryAll','gpuSystemwideStop'])assert.equal(authorisationReason(id),'');
        '''
        p=subprocess.run(['node','-e',code],capture_output=True,text=True);self.assertEqual(p.returncode,0,p.stderr)
    def test_inline_reminders_removed(self):
        self.assertNotIn('Authorisation to enable Apply supervised curve',HTML)
        p=LayoutParser();p.feed(HTML);self.assertIn('hidden',p.nodes['masterAuthorisationStatus'][0][1])
    def test_disabled_hover_and_keyboard(self):
        for phrase in ['pointer-events:none','pointerenter','focusin','aria-describedby',"tip.setAttribute('role','tooltip')",'wrap.tabIndex=blocked?0:-1']:
            self.assertIn(phrase,HTML)
    def test_recovery_controls_not_wrapped(self):
        ids=HTML.split('function installAuthorisationTooltips(){',1)[1].split('const entries=',1)[0]
        for name in ['fullSpeed','gpuStaticStop','gpuFactoryAll','gpuSystemwideStop']:
            self.assertNotIn(name,ids)
