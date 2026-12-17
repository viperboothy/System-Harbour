import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from lcd_repair import bucket_regions,safe_gap,install_gif_memory_checks

def record(i,start=0,size=0):
    r=bytearray(64);r[:2]=b'\x31\x04';r[14]=i
    if size:
        r[15]=i+1;r[16]=2;r[17:19]=start.to_bytes(2,'little');r[19:21]=size.to_bytes(2,'little');r[21]=1
    return r

def table(*records):
    result={i:record(i) for i in range(16)}
    result.update({r[14]:r for r in records});return result

class MemoryTests(unittest.TestCase):
    def test_allocation(self):
        regions=bucket_regions(table(record(0,0,100),record(2,200,100)),'test')
        self.assertEqual(safe_gap(regions,100),100)
        self.assertEqual(safe_gap(regions,101),300)
    def test_overlap_and_bounds(self):
        for t in (table(record(0,0,100),record(1,99,100)),table(record(0,24300,100))):
            with self.assertRaises(RuntimeError):bucket_regions(t,'test')
        with self.assertRaises(RuntimeError):safe_gap({0:(0,24320)},1)
    def test_index_mismatch(self):
        t=table();t[3]=record(4)
        with self.assertRaises(RuntimeError):bucket_regions(t,'test')
    def fixture(self,after):
        reply=bytearray(64);reply[14]=1
        d=SimpleNamespace(_query_buckets=Mock(side_effect=[table(record(0,0,100)),after]),_switch_bucket=Mock(return_value=True),_write_then_read=Mock(return_value=reply),bulk_device=SimpleNamespace(write=Mock(side_effect=lambda endpoint,data:len(data))))
        original=d._switch_bucket;install_gif_memory_checks(d)
        raw=d._query_buckets();return d,original,raw
    def test_verified_transfer(self):
        d,original,raw=self.fixture(table(record(0,0,100),record(1,100,10)))
        self.assertEqual(d._prepare_bucket(1,False),1)
        self.assertEqual(d._get_bucket_memory_offset(raw,1,10),[100,0])
        d._bulk_write([1,2]);self.assertTrue(d._switch_bucket(1));original.assert_called_once_with(1)
    def test_short_write(self):
        d,original,raw=self.fixture(table());d.bulk_device.write.side_effect=None;d.bulk_device.write.return_value=1
        with self.assertRaisesRegex(RuntimeError,'Incomplete'):d._bulk_write([1,2])
        original.assert_not_called()
    def test_no_overwrite(self):
        d,original,raw=self.fixture(table())
        with self.assertRaises(RuntimeError):d._prepare_bucket(0,True)
        d._write_then_read.assert_not_called()
    def test_failed_readback(self):
        d,original,raw=self.fixture(table(record(0,0,100)))
        d._get_bucket_memory_offset(raw,1,10)
        with self.assertRaisesRegex(RuntimeError,'readback'):d._switch_bucket(1)
        original.assert_not_called()
