import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from pathlib import Path
from lcd_repair import verify_gif_end

class DeveloperUpdateTests(unittest.TestCase):
    def test_gif_end_accepts_matching_reply_and_ignores_unrelated(self):
        replies=iter([bytes([0x75,1]+[0]*13),bytes([0x37,2]+[0]*12+[1])])
        d=SimpleNamespace(_write=Mock(),_read=lambda:next(replies),device=SimpleNamespace(clear_enqueued_reports=Mock()))
        write=d._write; verify_gif_end(d);d._write([0x36,2]);write.assert_called_once_with([0x36,2]);d.device.clear_enqueued_reports.assert_called_once()
    def test_gif_end_rejected(self):
        d=SimpleNamespace(_write=Mock(),_read=lambda:bytes([0x37,2]+[0]*13),device=SimpleNamespace(clear_enqueued_reports=Mock()))
        verify_gif_end(d)
        with self.assertRaisesRegex(RuntimeError,'rejected'):d._write([0x36,2])
    def test_gif_end_missing(self):
        d=SimpleNamespace(_write=Mock(),_read=lambda:b'',device=SimpleNamespace(clear_enqueued_reports=Mock()))
        verify_gif_end(d)
        with self.assertRaisesRegex(RuntimeError,'missing'):d._write([0x36,2])
    def test_non_end_write_untouched(self):
        d=SimpleNamespace(_write=Mock(),_read=Mock(),device=SimpleNamespace(clear_enqueued_reports=Mock()))
        write=d._write;verify_gif_end(d);d._write([0x38,1,4,0]);write.assert_called_once_with([0x38,1,4,0]);d._read.assert_not_called();d.device.clear_enqueued_reports.assert_not_called()
    def test_ui_has_disclosures_and_bounded_history(self):
        s=Path(__file__).with_name('interface.html').read_text()
        for phrase in ('id="commandDetails" class="developer-console" open','id="clearLog"','id="collapsePanels"','id="expandPanels"','appendLog(name,log)','logEntries.length>100','function restoreCoolant()','id="lcdIdleRecovery"'):
            self.assertIn(phrase,s)
        self.assertNotIn("$('commandDetails').open=false",s)
if __name__=='__main__':unittest.main()
