"""A3 preview curves never drive a session, service, firmware write or profile."""
from copy import deepcopy
import json
import shutil
import subprocess
import tempfile
import unittest
from test_dashboard20 import HTML, check_js
from cooling_tools import COOLING_SLOTS, validate_cooling_workspace
from gpu_cooling import validate_curve
from reliability import WorkspaceSettings

JS=HTML.split('/* Begin curves */')[-1].split('/* End curves */')[0]
PURE=HTML[HTML.index('function gpuCurveValid('):].split('\n')[0]+'\n'+JS.split('const workspaceEditors=')[0]
EXAMPLE={'labels':{slot:slot.title() for slot in COOLING_SLOTS},'groups':[
    {'name':'Case fans','members':['case1','case2'],'combine':'highest-demand',
     'hysteresis':2,'up':2,'down':45,'curves':{
         'cpu':[[35,40],[55,55],[70,80],[80,100]],
         'gpuHotspot':[[40,40],[60,55],[75,80],[85,100]],
         'liquid':[[26,40],[32,55],[37,80],[45,100]]}}]}


class Storage(unittest.TestCase):
    def test_round_trip_independent_of_profiles_and_approvals(self):
        with tempfile.TemporaryDirectory() as root:
            store=WorkspaceSettings(root,True)
            store.change(dict(operation='settings_save',section='cooling',revision=0,value=EXAMPLE))
            self.assertEqual(WorkspaceSettings(root,True).data['cooling'],EXAMPLE)
            self.assertNotIn('cooling',WorkspaceSettings(root,False).data)
            bad=deepcopy(EXAMPLE)
            bad['confirmed']=True
            with self.assertRaises(ValueError):
                store.change(dict(operation='settings_save',section='cooling',revision=1,value=bad))
            self.assertEqual(WorkspaceSettings(root,True).data['cooling'],EXAMPLE)

    def test_group_validation(self):
        for change in ({'name':'\n'}, {'members':[]},{'members':['pump']},{'members':['gpu','gpu']},
                       {'members':[[]]},{'curves':{}},{'curves':{'board':[[0,0]]}}, {'combine':'average'},
                       {'hysteresis':True},{'hysteresis':6},{'up':-1},{'up':16},{'down':121},
                       {'automatic':True},{'enabled':False},{'name':'\x00bad'}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                validate_cooling_workspace({**EXAMPLE,'groups':[{**EXAMPLE['groups'][0],**change}]})
        with self.assertRaises(ValueError):
            validate_cooling_workspace({**EXAMPLE,'groups':EXAMPLE['groups']*2})
        with self.assertRaises(ValueError):
            validate_cooling_workspace({**EXAMPLE,'labels':{**EXAMPLE['labels'],'gpu':'CaSe1'}})

    def test_point_bounds(self):
        for i,point in [(0,[24,39]),(0,[27.2,40]),(1,[28,60]),(1,[31,90]),(2,[33,90]),
                        (2,[34,79]),(3,[46,100]),(3,[45,99]),(3,[45,True]),(0,{}),(2,None)]:
            setting=deepcopy(EXAMPLE)
            setting['groups'][0]['curves']['liquid'][i]=point
            with self.subTest(point=point),self.assertRaises(ValueError):
                validate_cooling_workspace(setting)

    def test_review_never_requests_control(self):
        for call in ('api(', 'fetch(', 'gpuFanAction(', 'gpuSavedProfile(', 'action(', '.click(',
                     'queueProfilePatch(', 'systemwideAction(', 'dispatchEvent(', 'setInterval('):
            self.assertNotIn(call,JS)
        for token in ('setPointerCapture','getScreenCTM','ArrowDown','ArrowLeft','valueAsNumber',
                      "saveWorkspace('cooling'","reviewSettings('cooling'"):
            self.assertIn(token,JS)


@unittest.skipUnless(shutil.which('node'),'Node required')
class Curves(unittest.TestCase):
    def test_every_preset_passes_backend_and_transfer_validation(self):
        code=PURE+"""
const rows=[];
for(const key of ['quiet','balanced','performance']){
 const curves=fanPreset(key),args={members:['gpu'],curves:{gpuHotspot:curves.gpuHotspot}};
 for(const n of [3,4,5,7,10]){
  const info={points:Array(n).fill([0,0]),temp_min:25,temp_max:85,duty_min:20};
  const draft=nativeFanDraft(args,info);
  if(draft)rows.push({draft,info,curves});
 }
}
console.log(JSON.stringify(rows));"""
        rows=json.loads(subprocess.run(['node'],input=code,capture_output=True,text=True,check=True,timeout=8).stdout)
        self.assertGreaterEqual(len(rows),12)
        for row in rows:
            validate_curve(row['info'],row['draft']['points'])
            setting=deepcopy(EXAMPLE)
            setting['groups'][0]['curves']=row['curves']
            validate_cooling_workspace(setting)

    def test_missing_stale_changed_and_mixed_sources(self):
        check_js("""
const group={combine:'highest-demand',curves:fanPreset('quiet'),hysteresis:2,up:3,down:30};
const row={cpu:35,gpuHotspot:60,liquid:37,t:1,gpuPCI:'A'};
const prior=fanPreview(group,row);
assert.equal(prior.winner,'liquid');assert.equal(prior.demand,80);
assert.equal(fanPreview(group,null,prior),null);
for(const x of [null,undefined,NaN,0,-5,Infinity,155])assert.equal(fanPreview(group,{...row,cpu:x},prior),null);
assert.equal(fanPreview({...group,combine:'average'},row,prior),null);
assert.equal(fanPreview(group,{...row,liquid:36,t:2},prior).output,80);
const cool={...row,liquid:25,t:2};
assert.equal(fanPreview(group,cool,prior).output,78);
assert.equal(fanPreview(group,{...cool,t:13},prior).output,55);
assert.equal(fanPreview(group,{...cool,gpuPCI:'B'},prior).output,55);
assert.equal(fanPreview(group,{...row,cpu:90,t:1.1},prior).output,100);
const base=fanPreview(group,cool);
assert.equal(fanPreview(group,{...row,t:2.5},base).output,65);
""", PURE)

    def test_unrepresentable_combinations_never_stage(self):
        check_js("""
const curves=fanPreset('quiet'), liquid={liquid:curves.liquid};
assert.equal(nativeFanDraft({members:['radiator'],curves}),null);
assert.equal(nativeFanDraft({members:['gpu'],curves:liquid}),null);
assert.equal(nativeFanDraft({members:['radiator','case1'],curves:liquid}),null);
assert.equal(nativeFanDraft({members:['gpu'],curves:{gpuHotspot:curves.gpuHotspot}},null),null);
assert.equal(nativeFanDraft({members:['radiator'],curves:liquid}).points.length,3);
liquid.liquid[3][0]=42;assert.equal(nativeFanDraft({members:['radiator'],curves:liquid}),null);
""", PURE)

    def test_clamped_keyboard_and_drag_ranges(self):
        check_js("""
for(const [source,start] of Object.entries(fanPreset('balanced'))){
 for(let i=0;i<4;i++)for(const [t,d] of [[-200,-200],[500,500],[25.5,85.2],[15,200],[500,0]]){
   const points=fanMove(source,start,i,t,d);assert.ok(validateFanPoints(source,points));
   assert.equal(points.at(-1)[1],100);
 }
}
""", PURE)
