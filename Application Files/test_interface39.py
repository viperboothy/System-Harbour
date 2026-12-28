"""Screen presentation, anonymous reporting and brightness-only edits in isolation."""
import base64
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from game_profiles import GameProfiles
from portable import PortableController

ROOT = Path(__file__).parent
HTML = (ROOT / 'interface.html').read_text()


class BrightnessEdits(unittest.TestCase):
    def test_brightness_only_edits_preserve_the_profiles_own_graphic(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = PortableController(config=tmp, demo=True)
            c.action('startup')
            c.action('lcd', {'mode': 'liquid'})
            p = GameProfiles(c)
            p.patch_dashboard('Default', {'capture_display': 80})
            image = base64.b64encode((ROOT / 'samples/lcd-test.png').read_bytes()).decode()
            c.remember_applied_lcd({'mode': 'static', 'image': image})
            original = c.lcd_saved_path.read_bytes()
            view = p.patch_dashboard('Default', {'lcd_brightness': 0})
            self.assertEqual(view['profiles']['Default']['display'], {'mode': 'liquid', 'brightness': 0})
            view['profiles']['Default']['displayEnabled'] = False
            p.save(view, {'name': 'Default', 'brightness': 25})
            self.assertEqual(GameProfiles(c).state()['profiles']['Default']['display'], {'mode': 'liquid', 'brightness': 25})
            self.assertEqual(c.lcd_saved_path.read_bytes(), original)
            for patch in ({'lcd_brightness': True}, {'lcd_brightness': 101}, {'lcd_brightness': 30, 'capture_display': 5}):
                with self.assertRaises(ValueError):
                    p.patch_dashboard('Default', patch)
            c.selected['nzxt-kraken'] = 'Different'
            with self.assertRaises(ValueError):
                p.patch_dashboard('Default', {'lcd_brightness': 22})


@unittest.skipUnless(shutil.which('node'), 'Node required for UI tests')
class Presentation(unittest.TestCase):
    def run_js(self, script):
        js = "const assert=require('node:assert/strict');\n" + script
        result = subprocess.run(['node', '-e', js], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_anonymous_events_and_opt_in_hint(self):
        logic = HTML[HTML.index('function screenDifference('):HTML.index('let displayedRevision')]
        self.run_js(logic + """
        const state={desktop:'Home',games:{5:'Play'},profiles:{Home:{display:{brightness:0}},Play:{display:{brightness:100}}}};
        assert.match(screenDifference(state),/Desktop 0%.*100%/);
        state.profiles.Play.brightnessEnabled=false;
        assert.equal(screenDifference(state),'');
        const event={time:1,target:'Private name',trigger:'game',lighting:'failed',display:'accepted',retries:1,path:'/private'};
        const report=screenEventLines([event,{...event,trigger:'/private',display:'serial#'}],true).join(' ');
        assert.match(report,/Profile 1.*RGB failed.*LCD accepted.*1 retry.*Profile 1/);
        assert.doesNotMatch(report,/private|serial/i);
        """)

    def test_display_revision_only_stages_accepted_changes_and_preserves_drafts(self):
        logic = HTML[HTML.index('function screenDifference('):HTML.index("$('reviewProfileScreen').onclick")]
        self.run_js(logic + """
        const els={},$=id=>els[id]??={replaceChildren(){},oninput(){},files:[]};
        const hardware={},krakenFound=true,krakenReady=true,controlPrefsReady=true,busy=false,gameProfileBusy=false;
        const d={target:'Home',state:'accepted',brightness_applied:true,brightness:0,message:'Verify the physical LCD.'};
        const state={active:'Home',display_status:d,display_revision:1,trigger:'desktop',enabled:true,auto_brightness:true};
        renderScreenState(state);
        assert.equal($('brightness').value,'0');
        assert.match($('profileScreenLive').textContent,/desktop.*accepted.*0%/);
        $('brightness').value='37';
        renderScreenState(state);
        assert.equal($('brightness').value,'37');
        lcdDraftFields.add('brightness');
        renderScreenState({...state,display_revision:2});
        assert.equal($('brightness').value,'37');
        lcdDraftFields.clear();
        renderScreenState({...state,display_revision:3,display_status:{...d,state:'failed',brightness_applied:false,retryable:true}});
        assert.equal($('brightness').value,'37');
        assert.equal($('retryProfileDisplay').hidden,false);
        """)

    def test_quick_view_keeps_zero_and_missing_readings_distinct(self):
        logic = HTML[HTML.index('function quickReadings('):HTML.index('function refreshQuickView(')]
        self.run_js(logic + """
        assert.match(quickReadings(null),/Waiting/);
        const s=quickReadings({rpm:0,cpu:40.2,pump:null,gpuCore:65});
        assert.match(s,/CPU 40 °C.*GPU 65 °C/);
        assert.match(s,/Fan 0 RPM/);
        assert.match(s,/Pump —/);
        """)
