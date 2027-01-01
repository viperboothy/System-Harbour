"""Pure accounting tests. Only synthetic counters, no process enumeration or games."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from qa import measure, performance


def stat(pid,start,user,system):
    fields=['S']+['0']*19
    fields[11:15]=map(str,[user,system,999,999])
    fields[19]=str(start)
    return str(pid)+' (private ) name) '+' '.join(fields)+'\n'


class DashboardCadence(TestCase):
    def test_busy_stale_and_empty_samples_are_not_usable(self):
        for data in [None,{}, {'gpus':[]}, {'gpus':[{}]}, {'gpus':[{'rpm':False}]},
                     {'gpus':[{'rpm':float('inf')}]}, {'stale':True,'gpus':[{'rpm':50}]}]:
            with self.subTest(data=data):
                self.assertFalse(performance.usable_host(data))
        self.assertTrue(performance.usable_host({'gpus':[{'rpm':0}]}))
        def frame(values,ok=True,**flags):
            return dict(readings={'nzxt-kraken':dict(ok=ok,values=values)},**flags)
        for data in [None,{},frame({}),frame({'pump':1000},ok=False),frame({'fan':0},busy=True),
                     frame({'fan':0},stale=True),frame({'pump':-1}),frame({'liquid':float('nan')})]:
            with self.subTest(data=data):
                self.assertFalse(performance.usable_cooler(data))
        self.assertTrue(performance.usable_cooler(frame({'fan':0,'liquid':28.2})))

    def test_hidden_overview_throttles_without_thinning_monitor_requests(self):
        controller,profiles,monitor,reader=Mock(),Mock(),Mock(),Mock()
        controller.external.connection_health.return_value={}
        profiles.state.return_value={'library_revision':2}
        profiles.connections.return_value=[]
        monitor.sample_count=0
        monitor.snapshot.return_value={}
        reader.snapshot.side_effect=lambda:{'gpus':[{'rpm':0}]}
        for phase,host_reads in (('dashboard',10),('hidden_poll',4)):
            with self.subTest(phase=phase),patch.object(performance,'time') as clock,\
                    patch.object(performance,'resource') as usage,\
                    patch.object(performance,'memory',return_value={'Pss':25}):
                elapsed=[0]
                usage.getrusage.return_value.ru_maxrss=256
                clock.perf_counter.side_effect=lambda:elapsed[0]
                clock.process_time.return_value=0
                clock.sleep.side_effect=lambda dt:elapsed.__setitem__(0,elapsed[0]+dt)
                report=performance.phase(phase,10,1,controller,profiles,monitor,reader,[])
                self.assertIs(report['demo'],True)
                self.assertIs(report['renderer'],False)
                self.assertIs(report['usb_measured'],False)
                self.assertEqual(report['monitor_samples'],0)
                self.assertEqual(report['sampling'],'inconclusive')
                self.assertIsNone(report['median_interval_s'])
                self.assertEqual(report['reads'],10)
                self.assertEqual(report['peak_mib'],.25)
                self.assertEqual(monitor.snapshot.call_count,10)
                self.assertEqual(report['host_reads'],host_reads)
                self.assertEqual(reader.snapshot.call_count,host_reads)
                self.assertEqual(profiles.state.call_count,host_reads)
                self.assertEqual(profiles.state.call_args_list[0].kwargs,{'known_library':None})
                profiles.state.assert_called_with(known_library=2)
                for service in (reader,profiles,monitor):service.reset_mock()

    def idle_report(self,successful,memory):
        now=[0.0]
        controller,profiles,monitor=Mock(),Mock(),Mock()
        monitor.sample_count=0
        monitor.snapshot.return_value={}
        profiles.state.return_value={}
        def advance(dt):
            monitor.sample_count+=int(now[0].is_integer())
            now[0]+=dt
        with patch.object(performance,'time') as clock,patch.object(performance,'resource') as usage,\
                patch.object(performance,'memory',return_value=memory):
            usage.getrusage.return_value.ru_maxrss=100
            clock.perf_counter.side_effect=lambda:now[0]
            clock.process_time.return_value=0
            clock.sleep.side_effect=advance
            return performance.phase('idle',3,1,controller,profiles,monitor,None,successful)

    def test_failed_sampling_attempt_cannot_count_as_a_valid_interval(self):
        for successful in ([0,1,2],[0,2]):
            with self.subTest(successful=successful):
                report=self.idle_report(successful,{})
                self.assertEqual(report['monitor_attempts'],3)
                self.assertEqual(report['monitor_samples'],len(successful))
                self.assertEqual(report['sampling'],'inconclusive' if len(successful)<3 else 'simulated')
                self.assertEqual(report['max_interval_s'],successful[-1]-successful[-2])
                self.assertIsNone(report['pss_kib'])
                self.assertIsNone(report['pss_change_kib'])

    def test_invalid_timestamps_and_memory_cannot_suggest_stability(self):
        for times in ([0,1,1],[0,2,1],[0,1,float('nan')]):
            with self.subTest(times=times),self.assertRaises(ValueError):
                self.idle_report(times,{})
        for amount in (-1,False,float('inf')):
            with self.subTest(amount=amount):
                report=self.idle_report([0,1,2],{'Pss':amount})
                self.assertIsNone(report['pss_kib'])
                self.assertIsNone(report['pss_change_kib'])


class Counters(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def task(self,pid,start,user,system,pss,children=''):
        path=self.root/str(pid)
        thread=path/'task'/str(pid)
        thread.mkdir(parents=True)
        (thread/'children').write_text(children)
        (path/'stat').write_text(stat(pid,start,user,system))
        (path/'smaps_rollup').write_text(f'Rss: 15000 kB\nPss: {pss} kB\nPss_File: 123 kB\n')
        return path

    def test_tree_shared_roots_children_other_threads_and_private_output(self):
        parent=self.task(100,123,101,19,7000,'120')
        self.task(120,148,85,15,4000)
        self.task(125,140,12,8,5000)
        worker=parent/'task/105'
        worker.mkdir()
        (worker/'children').write_text('125 ')
        first=measure.snapshot([100,120],self.root)
        self.assertEqual(first,({(100,123):120,(120,148):100,(125,140):20},16000,0))
        w=measure.Window([100,120],100)
        w.add(2,*first)
        (parent/'stat').write_text(stat(100,123,103,22))
        (parent/'smaps_rollup').write_text('Pss: 8000 kB\n')
        w.add(12,*measure.snapshot([100,120],self.root))
        report=w.result()
        self.assertEqual(report['cpu_percent_one_core'],.5)
        self.assertEqual(report['median_pss_mb'],16.896)
        self.assertEqual(report['peak_pss_mb'],17.408)
        self.assertEqual(report['growth_pss_mb'],1.024)
        self.assertEqual(report['min_processes'],3)
        self.assertNotIn('private',json.dumps(report))

    def test_no_zero_substitution_for_unknown_counters(self):
        p=self.task(100,19,40,30,400)
        before=measure.snapshot([100],self.root)
        (p/'smaps_rollup').write_text('Rss: 8000 kB\n')
        after=measure.snapshot([100],self.root)
        self.assertEqual(after[1:],(None,0))
        w=measure.Window([100],100)
        w.add(0,*before);w.add(1,*after)
        self.assertIsNone(w.result()['peak_pss_mb'])
        self.assertEqual(w.result()['cpu_percent_one_core'],0)
        (p/'task/100/children').write_text('201')
        unreadable=measure.snapshot([100],self.root)
        self.assertEqual(unreadable[1:],(None,1))
        w.add(2,*unreadable)
        self.assertIsNone(w.result()['cpu_percent_one_core'])
        with self.assertRaises(ValueError):measure.snapshot([201],self.root)

    def test_ambiguous_memory_and_malformed_ticks_do_not_count(self):
        parent=self.task(5,1,10,0,0)
        for raw in ['Pss: 0 kB\nPss: 18000 kB\n','Pss: 5_0 kB','Pss: -1 kB\nPss: 0 kB']:
            with self.subTest(raw=raw):
                (parent/'smaps_rollup').write_text(raw)
                self.assertEqual(measure.snapshot([5],self.root),({(5,1):10},None,0))
        (parent/'stat').write_text(stat(5,1,'1_0',0))
        with self.assertRaises(ValueError):measure.snapshot([5],self.root)

    def test_empty_foreign_or_malformed_samples_cannot_report_idle(self):
        valid={(5,1):10}
        for roots,hz in [(None,100),([],100),([True],100),([5],float('inf')),([5],0)]:
            with self.subTest(roots=roots,hz=hz),self.assertRaises(ValueError):
                measure.Window(roots,hz)
        for counters in [{},{(7,1):1},{(5,1):1,(5,2):1},{(5,-1):1},
                         {(5,1):-1},{(5,1):False},{(5,1):float('nan')}]:
            with self.subTest(counters=counters),self.assertRaises(ValueError):
                measure.Window([5],100).add(0,counters,0,0)
        for when,pss,unreadable in [(float('inf'),0,0),(float('nan'),0,0),(1,-1,0),
                                     (1,float('nan'),0),(1,True,0),(1,0,-1)]:
            w=measure.Window([5],100)
            w.add(0,valid,0,0)
            with self.subTest(when=when,pss=pss,unreadable=unreadable),self.assertRaises(ValueError):
                w.add(when,valid,pss,unreadable)
            with self.assertRaises(ValueError):w.result()

    def test_reused_snapshot_and_rejected_sample_do_not_change_history(self):
        sample={(5,1):10,(6,1):10}
        w=measure.Window([5],100)
        w.add(0,sample,0,0)
        with self.assertRaises(ValueError):
            w.add(1,{(5,1):11,(6,1):9,(7,1):0},12,0)
        sample[(5,1)]=12
        w.add(2,sample,0,0)
        report=w.result()
        self.assertEqual(report['membership_changes'],0)
        self.assertEqual(report['cpu_percent_one_core'],1)
        self.assertEqual(report['median_pss_mb'],0)

    def test_reused_pid_and_child_exit_do_not_understate_totals(self):
        w=measure.Window([1],100)
        w.add(0,{(1,10):100,(2,11):200},3000,0)
        w.add(1,{(1,10):101,(2,44):1},1000,0)
        self.assertEqual(w.result()['membership_changes'],1)
        self.assertEqual(w.result()['matched_cpu_percent_one_core'],1)
        self.assertIsNone(w.result()['cpu_percent_one_core'])
        self.assertIsNone(w.result()['growth_pss_mb'])
        with self.assertRaisesRegex(ValueError,'identity'):
            w.add(2,{(1,50):500},3000,0)
        with self.assertRaisesRegex(ValueError,'backwards'):
            w.add(2,{(1,10):10},3000,0)

    def test_window_with_fixed_clock_and_argument_validation(self):
        readings=[({(10,55):100},130000,0),({(10,55):101},140000,0)]
        with (patch.object(measure,'snapshot',side_effect=readings),
              patch.object(measure.time,'monotonic',side_effect=[10,10.01,12.01]),
              patch.object(measure.time,'sleep') as delay,patch.object(measure.os,'sysconf',return_value=100)):
            report=measure.measure([10],2,2)
            delay.assert_called_once()
            self.assertEqual(report['cpu_percent_one_core'],.5)
            self.assertEqual(report['samples'],2)
        with patch.object(measure,'snapshot') as read,patch.object(measure.os,'sysconf') as hz:
            for args in [([],1,1),([0],1,1),([True],1,1),([10],0,1),([10],3,0),
                         ([10],True,1),([10],10,True),([10],10,float('nan'))]:
                with self.assertRaises(ValueError):measure.measure(*args)
            read.assert_not_called()
            hz.assert_not_called()

    def test_pairs_use_wall_time_for_average_fps_and_nearest_rank_tails(self):
        pairs=[]
        for trial in range(3):
            left,right=(self.root/f'frames-{trial}-{mode}.txt' for mode in ('off','on'))
            left.write_text('frame_ms\n'+'10\n'*100)
            right.write_text('10\n'*98+'14\n16\n')
            pairs.append((left,right))
        report=measure.paired(pairs)
        self.assertTrue(report['repeated'])
        self.assertAlmostEqual(report['median_impact_pct'],.9901,places=4)
        self.assertAlmostEqual(report['mean_impact_pct'],.9901,places=4)
        current=report['pairs'][0]['app_on']
        self.assertEqual(current['p95_ms'],10)
        self.assertEqual(current['p99_ms'],14)
        self.assertEqual(current['max_ms'],16)
        self.assertEqual(current['seconds'],1.01)
        self.assertNotIn(str(self.root),json.dumps(report))
        with self.assertRaises(ValueError):measure.paired(pairs[:1]*3)
        for data in ([],['0'],['nan'],['-1'],['inf'],['missing'],['1,2'],['1e-323'],['1e-307'],['60001']):
            with self.assertRaises(ValueError):measure.frame_summary(data)

    def test_each_matched_pair_has_equal_weight_and_outliers_remain_visible(self):
        pairs=[]
        for i,ms in enumerate((10,10,20)):
            left,right=(self.root/f'run-{i}-{mode}' for mode in ('off','on'))
            left.write_text('10\n'*20)
            right.write_text((str(ms)+'\n')*(20 if i!=2 else 10))
            pairs.append((left,right))
        report=measure.paired(pairs)
        self.assertEqual(report['median_impact_pct'],0)
        self.assertEqual(report['worst_impact_pct'],50)
        self.assertAlmostEqual(report['mean_impact_pct'],50/3,places=5)

    def test_missing_rows_and_invalid_numeric_text_are_not_frames(self):
        for row in ['', '  ', '1_0', None]:
            with self.subTest(row=row),self.assertRaises(ValueError):
                measure.frame_summary(['frame_ms','10',row,'10'])
        self.assertEqual(measure.frame_summary(['frame_ms\n','1.0e1\n'])['average_fps'],100)

    def test_repetition_is_not_evidence_of_matching_workloads(self):
        pairs=[]
        for i in range(3):
            off,on=(self.root/f'{i}-{side}' for side in ('off','on'))
            off.write_text('10\n'*40)
            on.write_text('10\n'*40)
            pairs.append((off,on))
        self.assertEqual(measure.paired(pairs[:1])['comparison'],'inconclusive')
        self.assertEqual(measure.paired(pairs)['comparison'],'review required')
        pairs[1][1].write_text('10\n')
        report=measure.paired(pairs)
        self.assertTrue(report['repeated'])
        self.assertEqual(report['mean_impact_pct'],0)
        self.assertEqual(report['unequal_duration_pairs'],[2])
        self.assertEqual(report['comparison'],'inconclusive')
        pairs[1][1].write_text('10\n\n10\n')
        with self.assertRaises(ValueError):measure.paired(pairs)

    def test_slow_counter_reads_do_not_start_a_busy_loop(self):
        with (patch.object(measure,'snapshot',return_value=({(10,55):100},130000,0)),
              patch.object(measure.time,'monotonic',side_effect=[10,12.7,14.01]),
              patch.object(measure.time,'sleep') as delay,patch.object(measure.os,'sysconf',return_value=100)):
            report=measure.measure([10],4,1)
        delay.assert_called_once()
        self.assertAlmostEqual(delay.call_args.args[0],.3)
        self.assertEqual(report['samples'],2)
