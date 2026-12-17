"""GPU profile editor startup regression tests (no physical fan commands)."""
import shutil
import subprocess
import unittest
from pathlib import Path

HTML=Path(__file__).with_name('interface.html').read_text()

class GPUStartupEditorTests(unittest.TestCase):
    def node(self,body):
        if not shutil.which('node'): self.skipTest('Node required')
        read=lambda a,b:HTML[HTML.index(a):HTML.index(b,HTML.index(a))]
        code=read('function restorePendingProfileGPUPlan(', 'function stageDashboardProfile(')
        code+=read('function masterCoolingPlan(', 'function masterCoolingState(')
        code+=read('function gpuCurveValid(', 'function syncCoolingMethod(')
        code+=read('function restoreGPUControlDraft(', 'function restoreControlPrefs(')
        stub="""
const assert=require('assert');const els={};function $(id){return els[id]??={value:'',checked:false,min:'15',max:'100',querySelector(){return {hidden:false}}}}
let gpu=null,name='Chosen',pendingGPU=null,pendingZeroGPU=false,pendingProfileGPUPlan=null;
let gpuControlBusy=false,systemwideBusy=false,staticPolling=false,points=null,status='',ok;
function selectedGPU(){return gpu}function selectedProfileName(){return name}
function renderGPUCurve(p){points=p.map(pair=>pair.slice())}
function gpuButtons(){}function refreshCoolingHeadings(){}function masterCoolingRefresh(){}
function controlValue(id,v){$(id).value=v}
function gpuResult(s,success=true){status=s;ok=success}
function profileCoolingLabel(p){return p}
const info={points:[[40,40],[50,50],[60,65],[70,85],[80,100]],suggested:[[40,40],[50,50],[60,65],[70,85],[80,100]],temp_min:30,temp_max:100,duty_min:30};
function device(pci='1',zero=true){return {pci,name:'GPU',fan_control:info,fan_diagnostics:{zero_rpm_editable:zero}}}
function queue(preset='quiet',floor=35,draft=null,included=true){pendingProfileGPUPlan={name,cooling:{preset,gpuFloor:floor,gpu:included},draft}}
"""
        r=subprocess.run(['node','-e',stub+code+body],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr)

    def test_delayed_gpu_detection_builds_master_preset_once(self):
        self.node("""
        queue();restorePendingProfileGPUPlan();assert(pendingProfileGPUPlan);assert.equal(points,null);
        gpu=device();restorePendingProfileGPUPlan();assert.equal(pendingProfileGPUPlan,null);
        assert.equal($('gpuCoolingMethod').value,'custom');assert.equal($('gpuFanPreset').value,'quiet');
        assert.equal(points[0][1],35);assert.equal($('gpuCurveZero').checked,false);assert(status.includes('not applied'));
        points[0][1]=42;restorePendingProfileGPUPlan();assert.equal(points[0][1],42);
        """)

    def test_matching_individual_draft_restores_saved_controls(self):
        self.node("""
        const draft={pci:'1',name:'GPU',points:[[40,42],[50,50],[60,65],[70,85],[80,100]],method:'custom',preset:'custom',zero:true,static:60,minimum:40,floor:42};
        queue('balanced',35,draft);gpu=device();restorePendingProfileGPUPlan();
        assert.deepEqual(points,draft.points);assert.equal($('gpuFanPreset').value,'custom');assert.equal($('gpuCurveZero').checked,true);
        assert.equal($('gpuStaticSpeed').value,'60');assert(status.includes('Saved GPU settings'));assert.equal(pendingGPU,null);
        """)

    def test_different_gpu_never_receives_individual_curve(self):
        self.node("""
        const draft={pci:'2',name:'GPU',points:[[40,80],[50,80],[60,80],[70,90],[80,100]],method:'custom',preset:'custom',zero:true};
        queue('performance',35,draft);gpu=device('1');restorePendingProfileGPUPlan();assert.equal(points[0][1],35);
        assert.equal($('gpuFanPreset').value,'cool');assert(status.includes('different-device'));assert.equal(draft.points[0][1],80);
        """)

    def test_zero_and_full_with_late_capability(self):
        self.node("""
        queue('zero',35);gpu=device('1',false);restorePendingProfileGPUPlan();assert.equal($('gpuFanPreset').value,'zero');assert.equal($('gpuCurveZero').checked,false);
        queue('zero',35);gpu=device();restorePendingProfileGPUPlan();assert.equal($('gpuCurveZero').checked,true);
        gpu=null;queue('full',null);restorePendingProfileGPUPlan();gpu=device();restorePendingProfileGPUPlan();
        assert.equal($('gpuFanPreset').value,'full');assert(points.every(p=>p[1]===100));assert.equal($('gpuCurveZero').checked,false);
        """)

    def test_invalid_floor_and_cancelled_or_excluded_profile(self):
        self.node("""
        gpu=device();queue('quiet',20);restorePendingProfileGPUPlan();assert.equal(points,null);assert.equal(ok,false);
        queue('quiet',35,null,false);restorePendingProfileGPUPlan();assert.equal(points,null);
        queue();name='Other';restorePendingProfileGPUPlan();assert.equal(points,null);assert.equal(pendingProfileGPUPlan,null);
        """)

    def test_busy_gpu_does_not_lose_pending_restore(self):
        self.node("""
        gpu=device();queue();gpuControlBusy=true;restorePendingProfileGPUPlan();assert(pendingProfileGPUPlan);assert.equal(points,null);
        gpuControlBusy=false;restorePendingProfileGPUPlan();assert(points);assert.equal(pendingProfileGPUPlan,null);
        """)

    def test_real_ui_wires_profile_and_detection_restore(self):
        self.assertIn('stageGPU=automatic',HTML)
        self.assertIn('restoreGPUControlDraft();restorePendingProfileGPUFloor();restorePendingProfileGPUPlan();',HTML)
        self.assertIn('stageDashboardProfile(gameState.profiles[name],true,false)',HTML)
        self.assertIn('pendingProfileGPUPlan=null;gpuSelection()',HTML)
