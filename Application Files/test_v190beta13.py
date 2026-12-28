"""Regression checks for beta.13 layout; no hardware access."""
import re
import unittest
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

HTML = Path(__file__).with_name('interface.html').read_text()

class Markup(HTMLParser):
    def __init__(self):
        super().__init__(); self.ids=[]; self.stack=[]; self.parents={}
    def handle_starttag(self, tag, attrs):
        a=dict(attrs); ident=a.get('id');
        if ident:
            self.ids.append(ident); self.parents[ident]=tuple(self.stack)
        if tag not in ('area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'):
            self.stack.append((tag,ident))
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                del self.stack[i:];break
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in ('area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'): self.handle_endtag(tag)

class TidyLayoutTests(unittest.TestCase):
    def test_no_duplicate_control_ids(self):
        p=Markup();p.feed(HTML);self.assertEqual([i for i,n in Counter(p.ids).items() if n>1],[])
    def test_thermal_stop_is_outside_switchable_pages(self):
        p=Markup();p.feed(HTML);parents=p.parents['thermalQuickStop'];self.assertIn(('div','thermalSessionNotice'),parents);self.assertFalse(any(i in ('dashboardPage','monitorPage','healthPage') for _,i in parents));self.assertIn(('main',None),parents)
        self.assertIn("$('thermalSessionNotice').hidden=!active;",HTML)
    def test_version_labels_match(self):
        from reliability import VERSION
        from cooler_adapters import VERSION as api_version
        self.assertEqual(VERSION,'1.9.0-beta.44');self.assertIn('System Harbour '+VERSION,HTML);self.assertIn('V'+VERSION,HTML)
        self.assertEqual(api_version,VERSION)
        self.assertIn("sessionRecording={schema:1,version:'"+VERSION+"'",HTML)
        self.assertTrue(Path(__file__).with_name('README.md').read_text().startswith('## v'+VERSION+' '))
        self.assertNotIn('System Harbour 1.8.82.20',HTML)
    def test_temperature_rules_remain_available(self):
        p=Markup();p.feed(HTML);self.assertEqual(p.ids.count('thermalLightingPanel'),1)
        for ident in ('thermalProfile','thermalSave','thermalLoad','thermalStart','thermalStop','thermalTargets'):
            self.assertIn(('section','thermalLightingPanel'),p.parents[ident])
        self.assertIn('<details class="thermal-saved">',HTML)
