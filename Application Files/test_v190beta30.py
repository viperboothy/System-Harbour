"""Profile/dashboard synchronization regressions. Simulated hardware and JS fixtures only."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from game_profiles import GameProfiles
from portable import PortableController

HTML=Path(__file__).with_name('interface.html').read_text()

class ProfileDashboardSyncTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.c=PortableController(config=tmp.name,demo=True)
        self.c.action('startup');self.c.action('external_scan')
        self.profiles=GameProfiles(self.c)
        d=self.profiles.state();d['profiles']['Default'].update(color='ff8040',brightness=50,effect='fixed')
        self.profiles.save(d)

    def test_manual_result_records_accepted_dashboard_commands(self):
        j=self.profiles.apply('Default')
        self.assertTrue(j['ok']);s=j['state']['lighting_dashboard']
        self.assertEqual(s['nzxt']['colors'],['804020'])
        # No display was captured. Manual recall leaves the backlight unchanged.
        self.assertIsNone(s['lcd_brightness'])
        self.assertEqual(len(s['external']),3)
        self.assertTrue(all(v['color']=='804020' for v in s['external'].values()))
        self.assertEqual(self.profiles.state()['lighting_dashboard'],s)

    def test_automatic_does_not_change_lcd_or_apply_cooling(self):
        j=self.profiles.apply('Default',automatic=True)
        self.assertIsNone(j['cooling'])
        self.assertIsNone(j['state']['lighting_dashboard']['lcd_brightness'])
        self.assertEqual(j['state']['active'],'Default')

    def test_failed_lcd_and_external_not_reported_as_accepted(self):
        original=self.c.run
        def run(args,*a,**k):
            if args[:4]==['set','lcd','screen','brightness']:return {'ok':False,'command':'LCD','output':'Failed'}
            return original(args,*a,**k)
        with patch.object(self.c,'run',side_effect=run),patch.object(self.c.external,'action',return_value=[{'ok':False,'command':'SDK','output':'Failed'}]):
            r=self.profiles.apply('Default')
        self.assertFalse(r['ok']);s=r['state']['lighting_dashboard']
        self.assertIsNone(s['lcd_brightness']);self.assertEqual(s['external'],{})
        self.assertEqual(s['nzxt']['colors'],['804020'])

    def test_lighting_excluded_clears_previous_snapshot(self):
        self.profiles.apply('Default')
        d=self.profiles.state();d['profiles']['Default']['lightingEnabled']=False
        self.profiles.save(d)
        j=self.profiles.apply('Default')
        self.assertTrue(j['lighting_skipped'])
        self.assertIsNone(j['state']['lighting_dashboard'])

    def node(self,js):
        if not shutil.which('node'):self.skipTest('Node required')
        r=subprocess.run(['node','-e',js],capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr)

    def test_custom_dropdown_marks_only_real_user_changes(self):
        fn=HTML[HTML.index('  function choose(c,i,source){'):HTML.index('  function render(c){')]
        self.node('''const assert=require('assert');const dashboardUserChanges=new WeakSet();
        const changes=[];function options(){return [{i:0,disabled:false},{i:1,disabled:false}]}
        function close(){} function refresh(){} const c={select:{selectedIndex:0,disabled:false,dispatchEvent:e=>{if(e.type==='change')changes.push(dashboardUserChanges.has(e));}},trigger:{focus(){}}};
        '''+fn+'''choose(c,1,{isTrusted:true});choose(c,0,{isTrusted:false});choose(c,1);assert.deepEqual(changes,[true,false,false]);''')
        self.assertIn('!event.isTrusted&&!dashboardUserChanges.has(event)',HTML)
        self.assertIn("if(id==='radiatorCoolingChoice')for(const key of ['coolMode','duty','stopTemp'])",HTML)

    def test_master_profile_floor_overrides_individual_draft_and_off_display(self):
        stage=HTML[HTML.index('function stageProfileCooling('):HTML.index('function stageAutomaticProfile(')]
        light=HTML[HTML.index('function showProfileLighting('):HTML.index('function showAcceptedExternalLighting(')]
        self.node('''const assert=require('assert');const els={};function $(id){return els[id]??={value:'',checked:false,min:'15',max:'100',masterFloorEdited:false,oninput(){},onchange(){}}}
        let pendingGPU=null,pendingZeroGPU=false,pendingProfileGPUFloor=null,pendingProfileGPUPlan=null,stagedProfileName=null;let gpu={pci:'1',name:'GPU',fan_control:{}};function selectedGPU(){return gpu}
        function selectedProfileName(){return 'Game'};function masterCoolingRefresh(){for(const id of ['masterGPUFloor','masterRadiatorFloor','masterCaseFloor'])if(!$(id).masterFloorEdited)$(id).value='40';}
        function refreshCoolingHeadings(){}function refreshProfileSummary(){}function restoreGPUControlDraft(){$('masterGPUFloor').value='90';$('masterGPUFloor').masterFloorEdited=true;pendingGPU=null;}function previewMaster(){}function curveUpdate(){}function restoreRadiatorChoice(){}
        const individualDraftValues=new Set(),individualDraftFlags=new Set();const hardware={rgb_effects:[]};let krakenFound=false,krakenReady=false;
        '''+light+stage+'''
        const p={off:true,effect:'fixed',color:'abcdef',brightness:90,cooling:{preset:'quiet',gpu:true,radiator:false,caseFans:true,gpuFloor:37,radiatorFloor:52,caseFloor:63,stopTemp:27},dashboardDraft:{gpuDraft:{pci:'1',name:'GPU'}}};
        stageDashboardProfile(p);assert.equal($('syncBrightness').value,0);assert.equal($('syncColor').value,'#abcdef');assert.equal($('masterCoolingPreset').value,'quiet');assert.equal($('masterGPUFloor').value,'37');assert.equal($('masterRadiatorFloor').value,'52');assert.equal($('masterCaseFloor').value,'63');assert.equal($('masterRadiator').checked,false);
        gpu=null;stageDashboardProfile(p,true);assert.equal(pendingProfileGPUPlan.name,"Game");assert.equal(pendingProfileGPUFloor.floor,37);gpu={fan_control:{}};restorePendingProfileGPUFloor();assert.equal($('masterGPUFloor').value,'37');assert.equal(pendingProfileGPUFloor,null);
        ''')

    def test_accepted_lighting_does_not_overwrite_unapplied_device(self):
        fn=HTML[HTML.index('function showAcceptedExternalLighting('):HTML.index('let systemwideActive=')]
        self.node('''const assert=require('assert');const els={extDevice:{value:'A'},extMode:{value:'old'},extColor:{value:'#ffffff'},brightness:{value:'80',oninput(){}},syncBrightness:{value:'50'}};function $(id){return els[id]}
        const appliedExternalLighting=new Map(),external={devices:[{key:'A',usable:true,modes:[{name:'Static'}]},{key:'B',usable:true,modes:[{name:'Static'}]}]};const hardware={rgb_effects:['fixed']};let profile={old:true},target='sync',krakenFound=true,krakenReady=true;function selectTarget(){}function renderProfile(){}function externalControls(){}function previewMaster(){}function nativeLightingEffect(){return 'fixed'}
        '''+fn+'''
        applyDashboardLightingResult({nzxt:{effect:'fixed',colors:['112233']},external:{B:{mode:'Static',color:'123456',uses_color:true}},lcd_brightness:null});assert.equal(els.extMode.value,'old');assert.equal(els.extColor.value,'#ffffff');assert.equal(els.brightness.value,'80');assert.deepEqual(profile.sync.colors,['112233']);els.extDevice.value='B';showAcceptedExternalLighting();assert.equal(els.extMode.value,'Static');assert.equal(els.extColor.value,'#123456');
        ''')
