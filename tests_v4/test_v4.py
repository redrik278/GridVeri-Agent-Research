import unittest
from gridveri_v4.data import label, states, parse_reports, storm_matches, summarize_outage
from gridveri_v4.engine import validate, score, report_context
from gridveri_v4.run import paired
class Tests(unittest.TestCase):
 def test_label(self):
  self.assertEqual(label('Physical threat excluding weather-- Suspicious activity'),'non_weather')
  self.assertEqual(label('Loss of service-Severe Weather'),'weather')
  self.assertIsNone(label('Physical threat excluding weather-- Unknown'))
 def test_states(self):
  self.assertEqual(states('North Carolina: South Carolina: '),['NORTH CAROLINA','SOUTH CAROLINA'])
 def test_reports(self):
  rows=[[2023,1,'01/05/2023 9:00 AM','01/05/2023 10:00 AM','1 Hours, 0 Minutes','Utility','WECC','Texas:','Alert-- Severe Weather',100,50000]]
  cases=parse_reports(rows,2023); self.assertEqual(len(cases),1); self.assertEqual(cases[0]['gold'],'weather')
  self.assertEqual(len(parse_reports(rows*2,2023)),1)
 def test_storm_scope(self):
  c={'date':'2023-01-05','states':['TEXAS']}; a=[{'state':'TEXAS','begin':'2023-01-04','end':'2023-01-04','id':'1'},{'state':'OHIO','begin':'2023-01-05','end':'2023-01-05','id':'2'}]
  self.assertEqual(storm_matches(c,a,0),[]); self.assertEqual(len(storm_matches(c,a,1)),1)
 def test_missing_outage(self):
  self.assertIsNone(summarize_outage([])['peak'])
 def test_outage_aggregation(self):
  self.assertEqual(summarize_outage([('2023-01-05 00:00',5),('2023-01-05 00:00',10),('2023-01-05 00:15',2)])['peak'],15)
 def test_citations(self):
  a=validate({'label':'weather','citations':['NOAA:1','BAD'],'peak':5}, {'NOAA:1':{},'OUT:1':{'peak':5}},True)
  self.assertEqual(a['label'],'uncertain'); self.assertFalse(a['citation_valid'])
 def test_no_citation(self):
  self.assertEqual(validate({'label':'weather','citations':[],'peak':None},{},True)['label'],'uncertain')
 def test_numeric_guard(self):
  self.assertIsNone(validate({'label':'weather','citations':['NOAA:1'],'peak':999},{'NOAA:1':{}},True)['peak'])
 def test_leakage(self):
  c={'date':'2023-01-05','states':['TEXAS'],'gold':'weather','reported_customers':12345,'id':'x'}
  self.assertNotIn('12345',report_context(c)); self.assertNotIn('gold',report_context(c))
 def test_abstention(self):
  self.assertFalse(score({'label':'uncertain','peak':None,'citations':[]},{'gold':'weather','peak':3})['correct'])
 def test_paired(self):
  self.assertEqual(paired([{'date':'2024-01-01','diff':0},{'date':'2024-02-01','diff':0}])['delta'],0)
if __name__=='__main__': unittest.main()

class SourceTests(unittest.TestCase):
 def test_documented_timestamp(self):
  import pandas as pd
  from gridveri_v4.data import normalize_timestamps
  self.assertEqual(normalize_timestamps(pd.Series(['01/05/23 00:15','2023-01-05T00:15:00Z'])).tolist(),['2023-01-05 00:15']*2)
 def test_wide_acquires_new_evidence(self):
  from gridveri_v4.data import evidence
  c={'date':'2023-01-05','states':['TEXAS']}
  r=[{'state':'TEXAS','begin':'2023-01-05','end':'2023-01-05','id':str(i),'text':'power outage','type':'Wind'} for i in range(4)]
  r.append({'state':'TEXAS','begin':'2023-01-04','end':'2023-01-04','id':'extra','text':'wind','type':'Wind'})
  self.assertEqual(evidence(c,r,{})['wide'][0]['id'],'extra')
 def test_missing_numeric_not_zero(self):
  a=validate({'label':'uncertain','citations':[],'peak':0},{},True); self.assertIsNone(a['peak'])
 def test_county_name_not_state(self):
  self.assertEqual(states('Oregon: Washington County, Multnomah County;'),['OREGON'])
 def test_state_only_list(self):
  self.assertEqual(states('Connecticut, Massachusetts, Maine'),['CONNECTICUT','MASSACHUSETTS','MAINE'])
