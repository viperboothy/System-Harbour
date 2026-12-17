"""GPU layout checks: disclosure grouping and always-visible safety/recovery."""
import unittest
from html.parser import HTMLParser
from pathlib import Path

class LayoutParser(HTMLParser):
    void={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
    def __init__(self):
        super().__init__();self.stack=[];self.nodes={}
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if 'id' in attrs:
            self.nodes.setdefault(attrs['id'],[]).append((tag,attrs,tuple(self.stack)))
        if tag not in self.void:self.stack.append((tag,attrs))
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in self.void:self.handle_endtag(tag)
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                del self.stack[i:];break

class GPUCoolingLayoutTests(unittest.TestCase):
    def setUp(self):
        self.p=LayoutParser();self.p.feed(Path(__file__).with_name('interface.html').read_text())
    def parents(self,id):
        self.assertEqual(len(self.p.nodes[id]),1,id)
        return self.p.nodes[id][0][2]
    def inside(self,id,parent):
        self.assertIn(parent,[a.get('id') for _,a in self.parents(id)])
    def test_safety_and_recovery_outside_disclosures(self):
        for id in ['gpuStaticStop','gpuStaticStatus','gpuSystemwideStatus','gpuFanResult','gpuActiveProfile']:
            self.inside(id,'gpuControlPanel');self.assertNotIn('details',[t for t,_ in self.parents(id)],id)
    def test_curve_editor_collapsed_but_primary_controls_visible(self):
        self.inside('gpuCurvePoints','gpuCurveEdit')
        for id in ['gpuFanRead','gpuFanSuggested','gpuFanReset']:self.inside(id,'gpuCoolingSettings')
        for id in ['gpuFanPreset','gpuCurveGraph','gpuCurveZero','gpuFanApply']:
            self.inside(id,'gpuFanEditor');self.assertNotIn('details',[t for t,_ in self.parents(id)])
    def test_advanced_and_diagnostic_grouping(self):
        for id in ['gpuAdvancedMinimum','gpuSavedProfile','gpuSystemwidePanel','gpuDriverRestore','gpuFactoryPanel']:self.inside(id,'gpuAdvancedOptions')
        for id in ['gpuResponseCopy','gpuResponseShow','gpuResponseText','gpuFanReport','gpuBaseline']:self.inside(id,'gpuTroubleshooting')
    def test_disclosures_closed_by_default(self):
        for id in ['gpuCurveEdit','gpuAdvancedOptions','gpuTroubleshooting']:
            tag,attrs,_=self.p.nodes[id][0];self.assertEqual(tag,'details');self.assertNotIn('open',attrs)
