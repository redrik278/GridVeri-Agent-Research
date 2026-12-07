"""Regression fixtures are software tests only, never experimental data."""
import pathlib
import tempfile
import unittest
from gridveri_v4.data import read_report_tables

class ReportEncodingTests(unittest.TestCase):
    def read(self, payload):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / 'report.html'
            path.write_bytes(payload)
            tables = read_report_tables(path)
            self.assertEqual(path.read_bytes(), payload)
            return tables[0].iloc[0, 0]

    def test_legacy_nbsp_with_wrong_utf8_meta(self):
        self.assertEqual(self.read(b'<html><head><meta charset="utf-8"></head><body><table><tr><td>Texas:\xa0Utility \x96 report</td></tr></table></body></html>'), 'Texas: Utility – report')

    def test_valid_utf8_is_preserved(self):
        self.assertEqual(self.read('<html><table><tr><td>Utility – report</td></tr></table></html>'.encode('utf-8')), 'Utility – report')

    def test_mixed_utf8_and_legacy_bytes(self):
        payload = '<html><table><tr><td>Utility – report'.encode('utf-8') + b'\xa0Texas:</td></tr></table></html>'
        self.assertEqual(self.read(payload), 'Utility – report Texas:')

    def test_unknown_bytes_fail_instead_of_silent_replacement(self):
        with self.assertRaises(UnicodeDecodeError):
            self.read(b'<html><table><tr><td>Utility \x81 report</td></tr></table></html>')

    def test_cached_report_parses_eligible_event_without_modifying_source(self):
        from gridveri_v4.data import get_reports, digest
        fields = ['2023','1','01/05/2023 9:00 AM','01/05/2023 10:00 AM','1 hour','Utility','WECC','Texas:\xa0','Alert-- Severe Weather','100','50000']
        payload = ('<html><head><meta charset="utf-8"></head><table><tr>' + ''.join('<td>'+x+'</td>' for x in fields) + '</tr></table></html>').encode('cp1252')
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp); p=root/'eia_2023.html'; p.write_bytes(payload)
            original=digest(p); manifest=[]; cases=get_reports(root,2023,manifest)
            self.assertEqual(len(cases),1)
            self.assertEqual(cases[0]['gold'],'weather')
            self.assertEqual(cases[0]['states'],['TEXAS'])
            self.assertEqual(digest(p),original)
            self.assertEqual(manifest[0]['sha256'],original)
