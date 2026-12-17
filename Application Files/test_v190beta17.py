"""Overview pagination and recording placeholder regressions; no hardware access."""
import unittest, shutil, subprocess
from pathlib import Path
HTML=Path(__file__).with_name('interface.html').read_text()
class PaginationTests(unittest.TestCase):
    def test_placeholder(self):
        self.assertIn('id="recordTitle" type="text" maxlength="100" placeholder="Test title"',HTML)
        self.assertNotIn('Euro Truck Simulator 2 – factory baseline',HTML)
    @unittest.skipUnless(shutil.which('node'),'Node required')
    def test_pagination_and_live_updates(self):
        source=HTML.split('const OVERVIEW_NOTICE_PAGE_SIZE=',1)[1].split('function renderOverviewNotifications(',1)[0]
        js=r'''
const assert=require('node:assert/strict');
const el={};const $=id=>el[id]??=({hidden:true,disabled:false,textContent:''});
let shown=[];const drawNotificationList=(host,model,limit)=>{shown=model.items.slice(0,limit)};
'''+ 'const OVERVIEW_NOTICE_PAGE_SIZE='+source+r'''
const update=n=>{overviewNoticeModel={items:Array.from({length:n},(_,i)=>i)};renderOverviewNoticePage()};
for(const n of [0,1,4]){update(n);assert.equal(shown.length,n);assert.equal($('notificationPagination').hidden,true);}
update(9);assert.deepEqual(shown,[0,1,2,3]);assert.equal($('notificationPagination').hidden,false);assert.equal($('notificationPrevious').disabled,true);assert.equal($('notificationPageLabel').textContent,'Page 1 of 3');
$('notificationNext').onclick();assert.deepEqual(shown,[4,5,6,7]);update(9);assert.deepEqual(shown,[4,5,6,7]);
$('notificationNext').onclick();assert.deepEqual(shown,[8]);assert.equal($('notificationNext').disabled,true);
update(5);assert.deepEqual(shown,[4]);assert.equal($('notificationPageLabel').textContent,'Page 2 of 2');
$('notificationPrevious').onclick();assert.deepEqual(shown,[0,1,2,3]);
$('notificationNext').onclick();update(4);assert.equal(overviewNoticePage,0);assert.equal($('notificationPagination').hidden,true);assert.deepEqual(shown,[0,1,2,3]);
'''
        subprocess.run(['node','-e',js],check=True)
