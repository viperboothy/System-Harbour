"""The watchdog view is explanatory and observational only."""
import shutil, subprocess, unittest
from pathlib import Path
from test_v1859 import LayoutParser
ROOT=Path(__file__).parent
HTML=(ROOT/'interface.html').read_text()
class WatchdogViewTests(unittest.TestCase):
    def test_panel_in_cooling_and_unique_ids(self):
        parser=LayoutParser();parser.feed(HTML)
        self.assertFalse([k for k,v in parser.nodes.items() if len(v)>1])
        self.assertIn('watchdogForeground',parser.nodes)
        self.assertIn('watchdogBackground',parser.nodes)
        self.assertIn('watchdogObserved',parser.nodes)
        start=HTML.index('<div data-settings-content="cooling"')
        self.assertLess(start,HTML.index('id="coolingWatchdogPanel"'))
        self.assertLess(HTML.index('id="coolingWatchdogPanel"'),HTML.index('id="radiatorCPUTools"'))
    def test_view_does_not_request_control_or_poll(self):
        script=HTML[HTML.index('// Read-only watchdog view:'):HTML.index('// Reliability tools:',HTML.index('// Read-only watchdog view:'))]
        for forbidden in ('api(', 'fetch(', 'staticSession(', 'systemwideRefresh(', 'setInterval(', 'setTimeout(', 'gpuFanAction('):
            self.assertNotIn(forbidden,script)
        self.assertIn('MutationObserver',script)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_active_stale_and_absent_states(self):
        fn=HTML[HTML.index('function watchdogSummary('):HTML.index('let watchdogForegroundAt=')]
        script=fn+'''
const assert=require('node:assert/strict');
const base={active:false,foreground:'',background:'Not active',capability:'absent',backgroundState:'inactive',foregroundAt:null,backgroundAt:99000,now:100000};
assert.equal(watchdogSummary(base).showGPU,false);
assert.equal(watchdogSummary({...base,active:true}).showGPU,true);
assert.equal(watchdogSummary({...base,foreground:'Recovery failed'}).showGPU,true);
assert.match(watchdogSummary({...base,active:true,foregroundAt:98000}).foreground,/reported active/);
assert.match(watchdogSummary({...base,active:true,foregroundAt:1000}).foreground,/stale/);
assert.match(watchdogSummary({...base,backgroundAt:1000}).background,/stale/);
assert.match(watchdogSummary({...base,foreground:'Recovery failed'}).foreground,/Recovery failed/);
assert.match(watchdogSummary({...base,capability:'unknown'}).availability,/not confirmed/);
assert.equal(watchdogSummary({...base,backgroundState:'unknown'}).showGPU,true);
'''
        subprocess.run(['node','-e',script],check=True)
