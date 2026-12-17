"""Exercise the real Settings click handler, not just its source text."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

HTML = Path(__file__).with_name('interface.html').read_text()

@unittest.skipUnless(shutil.which('node'), 'Node.js needed for UI logic tests')
class SettingsNavigationTests(unittest.TestCase):
    def test_open_close_and_category_links(self):
        code = HTML[HTML.index('function openSettings(page='):HTML.index('for(const b of settingsButtons)b.onclick=')]
        prelude = '''const assert=require('node:assert/strict');
let settingsPage='general', calls=[];
let settingsWindow={open:false,showModal(){assert(!this.open);this.open=true;calls.push('open');},close(){this.open=false;}};
const elements={openSettings:{},settingsSearch:{value:'old search'}};
const $=id=>elements[id];
const jump={dataset:{openSettings:'profiles'}};
const document={querySelectorAll:s=>[jump]};
function filterSettings(){calls.push('filter');}
function selectSettingsPage(p){calls.push(p);}
const thermalOwner='syncEffect';
'''
        assertions = '''
elements.openSettings.onclick();assert(settingsWindow.open);assert.equal(elements.settingsSearch.value,'');assert.deepEqual(calls,['filter','general','open']);
settingsWindow.close();jump.onclick();assert(settingsWindow.open);assert.equal(settingsPage,'profiles');assert.deepEqual(calls.slice(-3),['filter','profiles','open']);
openSettings('general');assert(settingsWindow.open);assert.equal(settingsPage,'general');assert.deepEqual(calls.slice(-2),['filter','general']);assert.equal(thermalOwner,'syncEffect');
settingsWindow.close();elements.openSettings.onclick();assert(settingsWindow.open);
'''
        result = subprocess.run(['node','-e',prelude+code+assertions],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
