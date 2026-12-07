import unittest, json, math
from gridveri_v3.engine import clean, candidates, decide, outcome, lower_bound, check_cohort, fold_splits
from gridveri_v3.run import expected_plan
class Tests(unittest.TestCase):
 def test_observation_view_has_no_label_or_warning(self):
  q={'peak':5,'values':[1,2,3,4,5,5],'warning':['WS'],'label':[20,10],'availability':[100]*6,'state':'X','fips':'00001','start':'2015-01-01','mean':3,'trend':0,'last':5}
  self.assertEqual(clean(q,False)['warning'],[]);self.assertNotIn('label',clean(q,False));self.assertEqual(clean(q,True)['warning'],['WS'])
 def test_candidate_budget_and_cost(self):
  self.assertEqual(candidates({'analog':.10,'trees':.03},.05),['analog']);self.assertEqual(candidates({'analog':.01},.05),[])
 def test_llm_can_choose_nonfirst_or_stop(self):
  class Fake:
   def ask(self,prompt,schema): return {'action':'trees'}
  self.assertEqual(decide(Fake(),{'analog':.12,'trees':.10},['analog','trees'],[1,6]),'trees')
 def test_joint_outcome(self):
  self.assertEqual(outcome([10,10],[10,10]),1);self.assertEqual(outcome([10,20],[10,10]),0)
 def test_lower_bounds(self):self.assertEqual(lower_bound([1,2],10),[10.,6.])
 def test_folds_disjoint(self):
  groups=['a','a','b','b','c','c','d','d'];splits=list(fold_splits(groups));self.assertEqual(sorted(i for _,te in splits for i in te),list(range(8)))
  for tr,te in splits:self.assertFalse(set(groups[i] for i in tr)&set(groups[i] for i in te))
 def test_cross_partition_duplicate_rejected(self):
  c={'splits':{k:[{'id':'same','split':k,'early':{'start':str(y)+'-01-01'}}] for k,y in zip(['train','development','calibration','test'],range(2015,2019))}}
  with self.assertRaises(ValueError):check_cohort(c,False)
 def test_plan_has_matched_nonllm(self):
  p=expected_plan(['a','b']);self.assertIn(('primary','deterministic','utility'),p);self.assertIn(('primary','a','agent'),p);self.assertIn(('archive_weather','b','agent'),p)

class ReportTests(unittest.TestCase):
 def test_report_empty_and_complete_evidence(self):
  import tempfile
  from pathlib import Path
  from gridveri_v3.run import report
  with tempfile.TemporaryDirectory() as d:
   out=Path(d);report(out,[],{}, {'state':'stopped_execution_gate'});self.assertTrue((out/'RUN_STATUS.json').exists());self.assertFalse((out/'evidence_draft.tex').exists())
   r={'id':'a','split':'test','mode':'primary','model':'qwen','method':'agent','block':'2018-01','fips':'1','state':'x','availability':90,'warning_present':False,'label':[10.,10.],'prediction':[10.,10.],'score':.1,'status':'ok','actions':['gb','analog'],'details':{'extra_tools':1},'seconds':1,'model_calls':1,'tokens':20}
   report(out,[r],{}, {'state':'complete_locked_holdout'});self.assertTrue((out/'evidence_draft.tex').exists());self.assertEqual(float(next(__import__('csv').DictReader((out/'metrics.csv').read_text().splitlines()))['joint_success']),1.0);self.assertFalse(json.loads((out/'RUN_STATUS.json').read_text())['submission_ready'])
 def test_journal_preserves_trial(self):
  import tempfile
  from pathlib import Path
  from gridveri_v2.run import Journal
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'j.sqlite';j=Journal(p);r={'id':'a','split':'development','model':'x','policy':'primary_agent','status':'error'};j.save(r);j.close();j=Journal(p);self.assertEqual(j.get(r,'x','primary_agent'),r);j.close()

if __name__=='__main__':unittest.main()
