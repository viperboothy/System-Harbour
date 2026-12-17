"""Settings navigation and layout regression tests (no hardware writes)."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from test_v1859 import LayoutParser

HTML=Path(__file__).with_name('interface.html').read_text()

class SettingsRefinementTests(unittest.TestCase):
    def test_categories_and_sidebar(self):
        pages=re.findall(r'data-settings-page="([^"]+)"',HTML)
        panes=re.findall(r'data-settings-content="([^"]+)"',HTML)
        self.assertEqual(len(pages),11)
        self.assertCountEqual(pages,panes)
        self.assertIn('class="settings-sidebar"',HTML)
        self.assertIn('class="settings-main"',HTML)
    def test_diagnostics_index_targets_exist(self):
        p=LayoutParser();p.feed(HTML)
        targets=re.findall(r'data-settings-jump="([^"]+)"',HTML)
        self.assertEqual(len(set(targets)),8)
        for target in targets:
            self.assertEqual(len(p.nodes[target]),1)
            self.assertIn('developer',[a.get('data-settings-content') for _,a in p.nodes[target][0][2]])
    def test_approval_grouping_retains_conditions(self):
        p=LayoutParser();p.feed(HTML)
        for id in ['stopConfirm','lowConfirm','hubConfirm','gpuSystemwideConfirm','extApproved','rememberLCD']:
            self.assertIn('approval-group',[a.get('class') for _,a in p.nodes[id][0][2]])
        self.assertIn('masterApprovalConditions',p.nodes)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_search_matches_all_words_and_ignores_case(self):
        fn=HTML.split('function settingsMatches(query){',1)[1].split('function selectSettingsPage',1)[0]
        js="""const assert=require('node:assert/strict');const settingsButtons=['general','developer','cooling'].map(page=>({dataset:{settingsPage:page}}));const settingsSearchIndex=new Map([['general','sensor refresh interval'],['developer','static fan testing fan calibration'],['cooling','gpu fan control']]);function settingsMatches(query){"""+fn+"""
assert.deepEqual(settingsMatches(' FAN  CALIBRATION ').map(b=>b.dataset.settingsPage),['developer']);assert.equal(settingsMatches('xyz').length,0);assert.equal(settingsMatches('').length,3);assert.equal(settingsMatches('sensor fan').length,0);"""
        subprocess.run(['node','-e',js],check=True)
