"""Fixtures test parsing and fail-closed gates only; not scientific data."""
import datetime as dt, unittest, tempfile, pathlib
from unittest.mock import patch
import extension as x

HEADER=['Event Month','Date Event Began','Time Event Began','Date of Restoration','Time of Restoration','Area Affected','NERC Region','Alert Criteria','Event Type','Demand Loss (MW)','Number of Customers Affected']
def row(month,date,area='Texas:',kind='Severe Weather'):
 return [month,date,'','','',area,'TRE','Physical threat excluding weather or natural disaster',kind,0,0]

class Amendment(unittest.TestCase):
 def test_native_event_type_not_alert_text(self):
  cases,audit=x.parse_doe_rows([HEADER,row('January','01/02/2023',kind='Vandalism')],set())
  self.assertEqual(cases[0]['gold'],'non_weather')
  self.assertEqual(cases[0]['source_row'],2)
  self.assertEqual(cases[0]['source'],x.DOE2023['url'])
 def test_missing_date_and_previous_date_still_excluded(self):
  cases,audit=x.parse_doe_rows([HEADER,row('August',''),row('January','01/02/2023'),row('February','02/03/2023')],{'2023-01-02'})
  self.assertEqual([c['date'] for c in cases],['2023-02-03'])
  self.assertEqual(audit['invalid_date'],1)
  self.assertEqual(audit['prior_date_excluded'],1)
  self.assertIn('2023-08',audit['reporting_months'])
 def test_excel_date_conversion_only_via_supplied_decoder(self):
  cases,_=x.parse_doe_rows([HEADER,row('January',44928)],set(),lambda v:dt.date(2023,1,2))
  self.assertEqual(cases[0]['date'],'2023-01-02')
 def test_ambiguous_overlap_removed(self):
  cases,_=x.parse_doe_rows([HEADER,row('January','2023-01-02'),row('January','2023-01-02',kind='Vandalism')],set())
  self.assertEqual(cases,[])
 def test_wrong_header_rejected(self):
  with self.assertRaises(ValueError):x.parse_doe_rows([['unrelated']*11,row('January','2023-01-02')],set())
 def test_gate_does_not_weaken(self):
  self.assertFalse(x.primary_adequate({'by_class':{'weather':19,'non_weather':33},'months':11}))
  self.assertFalse(x.primary_adequate({'by_class':{'weather':20,'non_weather':20},'months':5}))
  self.assertTrue(x.primary_adequate({'by_class':{'weather':20,'non_weather':20},'months':6}))
 def test_missing_reporting_month_not_filled_by_date(self):
  _,a=x.parse_doe_rows([HEADER,row('January','2023-08-01')],set())
  self.assertEqual(a['reporting_months'],['2023-01'])
  self.assertFalse(a['annual_reporting_months_complete'])

 def test_prepare_stops_before_evidence_and_keeps_old_gate(self):
  # The source acquisition boundaries are stubbed; the actual preparation
  # gate, split accounting and audit persistence execute unchanged.
  import pandas as pd
  with tempfile.TemporaryDirectory() as td:
   root=pathlib.Path(td);old_gate={'splits':{'test_2023':{'n':52}}};x.dump(root/'cohort_gate.json',old_gate)
   rows=[['2023',m,f'{m:02}/01/2023','','','','','Texas:','Alert-- Severe Weather',0,0] for m in range(1,13)]
   original=[{'id':'doe-only','date':'2023-01-02','states':['TEXAS'],'gold':'weather','split':'test_2023','source':x.DOE2023['url']}]
   p=root/'dummy';p.write_text('fixture')
   with patch.object(x,'OUT',root),patch.object(x,'RAW',root),patch.object(x,'source_path',return_value=(p,{'fixture':True})) as fetch,patch.object(x.d,'read_report_tables',return_value=[pd.DataFrame(rows)]),patch.object(x,'doe2023_reference',return_value=(original,{'annual_reporting_months_complete':True,'missing_reporting_months':[]},{'fixture':True})):
    with self.assertRaisesRegex(RuntimeError,'DOE 2023 residual holdout inadequate'):x.prepare()
    self.assertEqual(fetch.call_count,2) # only the EIA reference tables, no evidence downloads
   self.assertEqual(x.read(root/'cohort_gate_before_doe_amendment.json'),old_gate)
   a=x.read(root/'cohort_gate.json');self.assertEqual(a['splits']['test_2023']['n'],1)
   self.assertEqual(a['splits']['test_2023']['by_class'],{'weather':1})
   self.assertEqual(a['2023']['role'],'diagnostic only; not pooled')
   self.assertFalse((root/'prepared.lock.json').exists())
