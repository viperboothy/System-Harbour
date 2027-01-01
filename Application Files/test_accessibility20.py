"""Offline interface contracts. Real layout, controller and assistive technology need native checks."""
import re
import shutil
import unittest
from test_dashboard20 import HTML, check_js
from test_v1859 import LayoutParser


CSS=HTML.split('<style>')[1].split('</style>')[0]


class Controls(LayoutParser):
    def __init__(self):
        super().__init__()
        self.fields=[]
        self.labels=set()

    def handle_starttag(self,tag,attrs):
        node=dict(attrs)
        if tag=='label' and node.get('for'):
            self.labels.add(node['for'])
        self.fields.append((tag,node,tuple(self.stack)))
        super().handle_starttag(tag,attrs)


def contrast(a,b):
    def luminance(value):
        def linear(i):
            n=int(value[i:i+2],16)/255
            return n/12.92 if n<=.04045 else ((n+.055)/1.055)**2.4
        return sum(c*linear(i) for i,c in [(1,.2126),(3,.7152),(5,.0722)])
    high,low=sorted((luminance(a),luminance(b)),reverse=True)
    return (high+.05)/(low+.05)


class Access(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parser=Controls()
        cls.parser.feed(HTML)

    def test_fields_dialogs_and_relationships(self):
        p=self.parser
        self.assertFalse(p.labels-p.nodes.keys())
        self.assertFalse([k for k,v in p.nodes.items() if len(v)!=1])
        for tag,attrs,parents in p.fields:
            name=attrs.get('id',tag)
            for key in ('aria-labelledby','aria-describedby','aria-controls','aria-owns','list'):
                for target in attrs.get(key,'').split():
                    self.assertIn(target,p.nodes,name+' '+key)
            self.assertLessEqual(int(attrs.get('tabindex',0)),0,name)
            if tag=='img':self.assertIn('alt',attrs,name)
            if tag=='dialog':
                self.assertTrue(attrs.get('aria-label') or attrs.get('aria-labelledby'),name)
            if tag in ('input','select','textarea') and attrs.get('type')!='hidden':
                self.assertTrue(name in p.labels or attrs.get('aria-labelledby') or attrs.get('aria-label') or
                                any(parent=='label' for parent,_ in parents),name)

    def test_styles_present_in_packaged_html_and_adapt_to_narrow_windows(self):
        for selector in ('#homeWidgets>section','#homeOverview.compact #homeChart','#homeMetrics button',
                         '.studio-panel>summary','#planGraph circle[tabindex]:focus-visible','.rgb-layout',
                         '#rgbStrip button','#rgbScene span','.screen-layout','.screen-frame :is(canvas,img)',
                         '#switchDevices>div','#timelineGraph','#timelineCSV','#quickView :focus'):
            self.assertIn(selector,CSS)
        self.assertRegex(CSS,r'@media\(max-width:760px\)\{\.rgb-layout\{grid-template-columns:minmax\(0,1fr\)')
        self.assertIn('@media(max-width:780px){.screen-layout{grid-template-columns:1fr}',CSS)
        self.assertIn('@media(forced-colors:active)',CSS)
        self.assertIn('@media(prefers-reduced-motion:reduce)',CSS)
        self.assertIn('touch-action:none',CSS)
        self.assertEqual(CSS.count('{'),CSS.count('}'))
        self.assertNotIn('@import',CSS)

    def test_baseline_palette_for_labels_focus_and_control_boundaries(self):
        colours=dict(re.findall(r'--([a-z-]+):(#[0-9a-f]{6})',CSS))
        for text in ('text','muted','accent','mint','warn'):
            for bg in ('bg','panel','inset'):
                self.assertGreaterEqual(contrast(colours[text],colours[bg]),4.5,(text,bg))
        for bg in ('#242633',colours['panel'],colours['bg'],colours['inset']):
            self.assertGreaterEqual(contrast(colours['control-border'],bg),3)
            self.assertGreaterEqual(contrast(colours['accent'],bg),3)
        self.assertIn('border-color:var(--control-border)',CSS)
        self.assertIn('outline:3px solid #d3bfff',CSS)

    def test_overview_reflow_and_settings_search_label(self):
        # Keep the keyboard fixture's breakpoints in sync with the real styles.
        self.assertIn('@media(max-width:900px){.home-summary{grid-template-columns:1fr 1fr}',CSS)
        self.assertRegex(CSS,r'@media\(max-width:540px\)\{\s*#homeOverview \.home-title,'
                              r'#homeOverview \.home-bar\{[^}]*flex-direction:column\}[^@]*'
                              r'\.home-summary,\.home-links,\.screen-layout\{grid-template-columns:minmax\(0,1fr\)')
        self.assertIn('#homeMetrics{grid-template-columns:repeat(auto-fit,minmax(min(100%,122px),1fr))}',CSS)
        self.assertIn('.app-select-value{min-width:0;overflow-wrap:anywhere}',CSS)
        self.assertRegex(CSS,r'@media\(max-width:680px\)\{[^@]*\.settings-nav\{flex-direction:row;overflow-x:auto')
        self.assertIn('.settings-nav button:focus-visible{outline-offset:-4px}',CSS)
        self.assertIn('settingsSearch',self.parser.labels)
        labels=re.findall(r'\.settings-sidebar \.settings-search label\{([^}]+)\}',CSS)
        self.assertTrue(labels)
        self.assertNotIn('display:none',''.join(labels))

    def test_page_navigation_can_wrap_enlarged_text(self):
        # The narrow buttons used to share ~79 px of text space each at
        # 320 px. "Monitoring" at a 13 px glyph advance needs 130 px.
        small=re.search(r'@media\(max-width:780px\)\{[^@]*?\.page-nav\{([^}]+)\}'
                        r'\.page-nav button\{([^}]+)\}',CSS)
        self.assertIsNotNone(small)
        self.assertIn('flex-wrap:wrap',small[1])
        self.assertIn('flex:1 1 auto',small[2])
        self.assertIn('overflow-wrap:anywhere',small[2])

    def test_short_window_allows_scrolling_past_settings_headers(self):
        # At 320 x 200 the titles, search and category strip can consume
        # the full height. Let the entire dialog scroll in this layout.
        short=re.search(r'@media\(max-height:400px\)\{((?:[^{}]|\{[^{}]*\})*)\}',CSS)
        self.assertIsNotNone(short)
        rules=short[1]
        self.assertIn('.settings-shell{overflow-y:auto',rules)
        self.assertIn('.settings-workspace,.settings-main,.settings-body{flex:none}',rules)
        self.assertIn('.settings-body{overflow:visible}',rules)

    def test_overview_and_open_dropdown_contrast(self):
        # Sample the actual declarations, including the popup outside the
        # dashboard. This does not measure a rendered, composited window.
        palette=dict(re.findall(r'--([\w-]+):(#[0-9a-f]{6})',CSS))
        def colours(selector,prop):
            rules=re.findall(r'(?:^|[{}])\s*'+re.escape(selector)+r'\{([^{}]+)\}',CSS,re.M)
            values=[v for rule in rules for k,sep,v in (p.partition(':') for p in rule.split(';'))
                    if sep and k.strip()==prop]
            self.assertTrue(values,(selector,prop))
            value=re.sub(r'var\(--([\w-]+)\)',lambda m:palette[m[1]],values[-1])
            return ['#'+(''.join(ch*2 for ch in h) if len(h)==3 else h)
                    for h in re.findall(r'#([a-f0-9]{6}|[a-f0-9]{3})\b',value)]
        def colour(selector,prop):
            value,=colours(selector,prop)
            return value
        def check(fg,bg,minimum=4.5):
            with self.subTest(foreground=fg,background=bg):
                self.assertGreaterEqual(contrast(fg,bg),minimum)

        popup='.app-select-menu'
        background=colour(popup,'background')
        check(colour(popup,'color'),background)
        check(colour(popup,'border'),background,3)
        thumb,track=colours(popup,'scrollbar-color')
        check(thumb,track,3)
        active='.app-select-option.active'
        selected='.app-select-option[aria-selected=true]'
        check(colour('.app-select-option','color'),colour(active,'background'))
        check(colour(selected,'color'),colour(selected,'background'))
        check(colour(active,'outline'),colour(active,'background'),3)
        check(colour(active,'outline'),colour(selected+'.active','background'),3)
        focus=colour('button:focus-visible,select:focus-visible,input:focus-visible','outline')
        for state,container in [('.settings-nav button','.settings-sidebar'),
                                ('.settings-nav button[aria-pressed=true]','.settings-nav button[aria-pressed=true]')]:
            check(colour(state,'color'),colour(container,'background'))
            check(focus,colour(container,'background'),3)
        warning='#homeUrgent,.workspace-error'
        check(colour(warning,'color'),colour(warning,'background'))
        labels='.home-summary>div>:is(span,label),#homeMetrics span,.home-links span'
        gradient=colours('.home-summary','background')
        self.assertEqual(len(gradient),2)
        pressed='#homeHealth:hover,.home-links button:hover,#homeOverview button[aria-pressed=true]'
        for bg in [*gradient,palette['inset'],colour(pressed,'background')]:
            check(colour(labels,'color'),bg)
            check(palette['text'],bg)
            check(focus,bg,3)

    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_dropdown_names_visible_focus_keyboard_and_live_changes(self):
        script=HTML[HTML.index('function appSelectName('):]
        script=script[:script.index('return register;\n})();')+len('return register;\n})();')]
        check_js(r"""
class Element {
 constructor(tag){this.tag=tag;this.attrs={};this.listeners={};this.children=[];this.dataset={};this.style={};
  this.classList={add(){},toggle(){}};this.isConnected=true;this.scrollHeight=100;this.scrollTop=0;this.clientHeight=80;}
 getAttribute(k){return this.attrs[k]??null;}
 hasAttribute(k){return k in this.attrs;}
 setAttribute(k,v){this.attrs[k]=String(v);}
 removeAttribute(k){delete this.attrs[k];}
 addEventListener(name,f){this.listeners[name]=f;}
 dispatchEvent(e){this.listeners[e.type]?.(e);}
 focus(){document.activeElement=this;this.listeners.focus?.();}
 getBoundingClientRect(){return {left:240,top:240,bottom:274,width:121};}
 getClientRects(){return this.isConnected?[{}]:[];}
 closest(){return null;}
 append(...others){this.children.push(...others);for(const o of others)o.parent=this;}
 before(el){this.wrapper=el;}
 remove(){this.parent.children=this.parent.children.filter(x=>x!==this);}
 replaceChildren(...parts){this.children=[];this.append(...parts);}
 querySelectorAll(){return this.children.filter(el=>el.attrs.role==='option');}
 querySelector(s){return this.children.find(el=>el.dataset.index==s.match(/[0-9]+/)[0]);}
}
const window=new Element(),document=new Element(),innerHeight=320,innerWidth=320;
let refresh,observer;
const setInterval=f=>refresh=f;
class MutationObserver {constructor(f){observer=f;}observe(){}disconnect(){}}
const dashboardUserChanges=new WeakSet();
document.createElement=t=>new Element(t);document.body=new Element('body');
document.querySelectorAll=()=>[];
const label=new Element('label');
label.textContent='Choose a presetQuietBalancedPerformance';
label.cloneNode=()=>{
 const copy={textContent:label.textContent,querySelectorAll(s){
  assert(s.includes('select'));
  return [{remove:()=>copy.textContent=' Choose  a   preset '}];
 }};
 return copy;
};
document.getElementById=id=>id==='label'?label:null;
"""+script+r"""
const select=new Element('select');select.id='preset';select.labels=[label];select.selectedIndex=0;
select.setAttribute('aria-describedby','help');
select.options=['Quiet','Hidden','Unavailable','Balanced','Performance'].map((label,i)=>({
 label,disabled:i===2,hidden:i===1,closest:()=>null}));
installDynamicDropdown(select);
const trigger=select.wrapper.children[1];
assert.equal(trigger.getAttribute('aria-label'),'Choose a preset');
assert.equal(trigger.getAttribute('aria-describedby'),'help');
assert.equal(trigger.getAttribute('aria-controls'),null);
assert.equal(select.tabIndex,-1);
select.focus();assert.equal(document.activeElement,trigger);
function key(k){
 let prevented=false;
 trigger.listeners.keydown({key:k,preventDefault(){prevented=true;},stopPropagation(){},isTrusted:true});
 if(k!=='Tab')assert(prevented);
}
key('Enter');assert.equal(trigger.getAttribute('aria-expanded'),'true');
const menu=document.body.children[0];assert.equal(menu.getAttribute('role'),'listbox');
assert.equal(menu.id,trigger.getAttribute('aria-controls'));
assert.equal(menu.children.length,4);
assert.equal(menu.children[1].getAttribute('aria-disabled'),'true');
assert(parseFloat(menu.style.left)+parseFloat(menu.style.width)<=innerWidth);
key('ArrowDown');assert.equal(trigger.getAttribute('aria-activedescendant'),'preset-menu-3');
key('Escape');assert.equal(select.selectedIndex,0);assert.equal(trigger.getAttribute('aria-controls'),null);
assert.equal(trigger.getAttribute('aria-activedescendant'),null);
assert.equal(document.body.children.length,0);
key('p');key('Enter');assert.equal(select.selectedIndex,4);
assert.equal(document.activeElement,trigger);
key('Home');key(' ');assert.equal(select.selectedIndex,0);
key('End');key('Tab');assert.equal(select.selectedIndex,0);
key('ArrowDown');select.disabled=true;observer();
assert.equal(trigger.getAttribute('aria-expanded'),'false');
assert.equal(trigger.disabled,true);assert.equal(select.selectedIndex,0);
select.disabled=false;select.selectedIndex=3;refresh();
assert.equal(trigger.children[0].textContent,'Balanced');
key('Enter');select.isConnected=false;refresh();assert.equal(document.body.children.length,0);
select.labels=[];select.setAttribute('aria-label','Short');
assert.equal(appSelectName(select),'Short');
select.setAttribute('aria-labelledby','label');
assert.equal(appSelectName(select),'Choose a preset');
""",'')
