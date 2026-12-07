import csv, json, tempfile, pathlib, unittest
from gridveri_v51 import benchmark as b,run
class Reporting(unittest.TestCase):
 def test_source_csv(self):
  with tempfile.TemporaryDirectory() as td:
   p=pathlib.Path(td)/'t.csv';fields=['year','began','states','event_type','source_url','customers_affected','demand_loss_mw','start_date_missing']
   with p.open('w',newline='') as f:
    w=csv.writer(f);w.writerow(fields);w.writerow([2022,'2022-02-01','TX','Equipment Failure','https://example.invalid/official','0','0','False']);w.writerow([2022,'2022-03-01','TX','Severe Weather','https://example.invalid/official','100','0','True'])
   rows,audit=b.parse_csv(p);self.assertEqual(len(rows),1);self.assertEqual(rows[0]['impact'],'zero_or_unreported');self.assertEqual(audit['missing_date'],1)
 def test_balanced_metric_penalizes_abstention(self):
  base={'split':'test','model':'m','method':'adaptive','status':'ok','peak_reference':None}
  rows=[{**base,'gold':'weather','correct':True,'answered':True},{**base,'gold':'non_weather','correct':False,'answered':False}]
  m=run.metrics(rows)[0];self.assertEqual(m['balanced_accuracy'],.5);self.assertEqual(m['coverage'],.5);self.assertEqual(m['selective_accuracy'],1)
 def test_paired_single_class(self):
  x=run.paired([{'date':'2022-01-01','gold':'weather','diff':1}]);self.assertIsNone(x['balanced_accuracy_delta']);self.assertIsNone(x['ci95'])
 def test_paired_balanced(self):
  x=run.paired([{'date':'2022-01-01','gold':'weather','diff':1},{'date':'2022-01-02','gold':'non_weather','diff':-1}]);self.assertEqual(x['balanced_accuracy_delta'],0);self.assertIsNone(x['ci95'])
 def test_coverage_failure(self):
  rows=[]
  for sp,y,n in [('development',2019,20),('calibration',2020,20),('test',2022,40)]:
   for lab in ['weather','non_weather']:
    for i in range(n):rows.append({'split':sp,'gold':lab,'date':f'{y}-{i%12+1:02d}-{i//12+1:02d}','evidence':{'outage':[],'grid':[]}})
  self.assertTrue(b.audit(rows)['pass']);self.assertFalse(b.audit(rows,True)['pass'])
if __name__=='__main__':unittest.main()
