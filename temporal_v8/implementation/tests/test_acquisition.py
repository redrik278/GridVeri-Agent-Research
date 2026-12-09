"""Synthetic CSV/HTML records below are software fixtures only."""
import unittest,tempfile,pathlib,csv
from unittest.mock import patch
import extension as x
class Acquisition(unittest.TestCase):
 def test_reporting_months_include_rows_without_incident_dates(self):
  rows=[['2023',m, f'{m:02}/01/2023 1:00 PM' if m!=8 else '. .','','','','','Texas:','Alert-- Severe Weather',0,0] for m in range(1,13)]
  audit=x.audit_report_coverage(rows,2023)
  self.assertEqual(audit['reporting_months'],[f'2023-{m:02}' for m in range(1,13)])
  self.assertNotIn('2023-08',audit['valid_incident_date_months'])
  self.assertEqual(audit['missing_or_invalid_incident_dates'],1)
  self.assertTrue(audit['annual_reporting_months_complete'])
  cases,counts=x.parse_rows(rows,2023,set())
  self.assertEqual(len(cases),11)
  self.assertEqual(counts['invalid_date'],1)
 def test_missing_reporting_month_still_fails_annual_gate(self):
  rows=[['2023',m,f'{m:02}/01/2023','','','','','Texas:','Alert-- Severe Weather',0,0] for m in range(1,12)]
  rows += [['2024',12,'12/01/2024','','','','','Texas:','Alert-- Severe Weather',0,0],['2023',13,'12/02/2023','','','','','Texas:','Alert-- Severe Weather',0,0]]
  audit=x.audit_report_coverage(rows,2023)
  self.assertFalse(audit['annual_reporting_months_complete'])
  self.assertEqual(audit['missing_reporting_months'],['2023-12'])
  self.assertEqual(audit['invalid_reporting_month_rows'],1)
 def test_disk_backed_outage_deduplicates_county_timestamp(self):
  with tempfile.TemporaryDirectory() as t,patch.object(x,'RAW',pathlib.Path(t)):
   p=pathlib.Path(t)/'data.csv';p.write_text('state,run_start_time,customers_out,fips_code\nTexas,2023-01-01 00:00,12,48001\nTexas,2023-01-01 00:00,9,48001\nTexas,2023-01-01 00:00,5,48003\nTexas,2023-01-01 00:15,4,48001\nTexas,2023-01-02 00:00,999,48001\n')
   r=x.outage_for_cases(p,[{'date':'2023-01-01','states':['TEXAS']}]);self.assertEqual(r[('TEXAS','2023-01-01')],{'peak':17.0,'quarter_hours_observed':2,'observed_customer_hours':5.25})
 def test_grid_only_downloads_required_half(self):
  with tempfile.TemporaryDirectory() as t:
   p=pathlib.Path(t)/'g.csv';p.write_text('Balancing Authority,UTC Time at End of Hour,Demand (MW),Net Generation (MW)\nA,2024-03-01 01:00,40,30\nB,2024-03-01 01:00,20,25\nA,2024-03-01 02:00,70,55\n')
   with patch.object(x,'source_path',return_value=(p,{'fixture':True})) as mock:
    r=x.grid_for_dates(2024,{'2024-03-01'},[]);self.assertEqual(mock.call_count,1);self.assertTrue(mock.call_args.args[0]['path'].endswith('Jan_Jun.csv'));self.assertEqual(r['2024-03-01']['max_reported_demand_mw'],70)
if __name__=='__main__':unittest.main()
