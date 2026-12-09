import unittest,tempfile,pathlib,json
import extension as x
class Tests(unittest.TestCase):
 def test_alert_criteria_not_label(self):
  self.assertEqual(x.report_label('Physical threat excluding weather or natural disaster-- Suspicious activity'),'non_weather')
 def test_single_hyphen_and_mixed(self):
  self.assertEqual(x.report_label('Loss of electric service-Severe Weather'),'weather')
  self.assertIsNone(x.report_label('Alert-- Severe Weather and equipment failure'))
 def test_no_county_state_confusion(self):
  self.assertEqual(x.geography('Oregon: Washington County;'),{'OREGON':['WASHINGTON']})
 def test_date_exclusion(self):
  r=['2023',1,'01/07/2023 3:00 PM','','','','','California:','Alert-- Severe Weather',0,0]
  self.assertEqual(x.parse_rows([r],2023,{'2023-01-07'})[0],[])
 def test_no_impact_filter(self):
  r=['2023',1,'01/07/2023 3:00 PM','','','','','California:','Alert-- Vandalism',0,0]
  self.assertEqual(x.parse_rows([r],2023,set())[0][0]['gold'],'non_weather')
 def test_conflicting_overlap(self):
  rs=[{'id':str(i),'date':'2023-01-01','states':s,'gold':g} for i,(s,g) in enumerate([(['A'],'weather'),(['A','B'],'weather'),(['B'],'non_weather')])];self.assertEqual(x.dedup(rs),[])
 def test_payload_no_gold(self):
  c={'id':'a','date':'2023-01-01','states':['TEXAS'],'counties':{},'gold':'weather','reported_type':'secret','source':'secret','evidence':[]}
  self.assertNotIn('secret',json.dumps(x.packet(c,[])));self.assertNotIn('gold',json.dumps(x.packet(c,[])))
 def test_bad_citation_fails(self):
  self.assertFalse(x.valid({'p_weather':.3,'ids':['fake']},[{'id':'real'}]))
 def test_probability_finite(self):
  self.assertFalse(x.valid({'p_weather':float('nan'),'ids':[]},[]));self.assertFalse(x.valid({'p_weather':True,'ids':[]},[]))
 def test_no_evidence_not_verified(self):
  self.assertFalse(x.context_verified({'p_weather':.1,'ids':[]},[]))
 def test_weight_ties_prefer_zero(self):
  rs=[{'gold':'weather','base':.9,'agent':.9},{'gold':'non_weather','base':.1,'agent':.1}];self.assertEqual(x.choose_weight(rs),0)
 def test_abstention_penalty(self):
  m=x.metrics([{'gold':'weather','label':'weather'},{'gold':'non_weather','label':'uncertain'}]);self.assertEqual(m['balanced_accuracy'],.5);self.assertEqual(m['coverage'],.5)
 def test_missing_class(self):
  self.assertIsNone(x.metrics([{'gold':'weather','label':'weather'}])['balanced_accuracy'])
 def test_atomic_checkpoint(self):
  with tempfile.TemporaryDirectory() as t:
   p=pathlib.Path(t)/'x.json';x.dump(p,{'x':1});self.assertEqual(json.loads(p.read_text()),{'x':1});self.assertFalse(p.with_suffix('.json.tmp').exists())
 def test_paired_identical(self):
  rs=[{'date':'2023-01-01','gold':'weather','a':'weather','b':'weather'},{'date':'2023-02-01','gold':'non_weather','a':'non_weather','b':'non_weather'}];self.assertEqual(x.paired(rs,'a','b')['delta'],0)
if __name__=='__main__':unittest.main()
