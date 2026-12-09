"""Software-only integration test using real archived contexts and a stub at the Ollama boundary.
No resulting metrics are research evidence; temporary outputs are deleted.
"""
import copy,json,pathlib,tempfile,unittest
from unittest.mock import patch
import extension_2025 as x
class Pipeline2025(unittest.TestCase):
 def test_calibration_lock_before_test_and_resume(self):
  old=x.read(x.INPUT/'older_contexts.json');cases=[]
  # All numeric context comes from the real archived cohorts; split names in this
  # integration test are fixture roles only. No new holdout labels are used.
  for split,year in [('development','2019'),('calibration','2020'),('test_2025','2021'),('test_2024','2022')]:
   for lab in x.LABS:
    sub=[c for c in old if c['date'].startswith(year) and c['gold']==lab][:2]
    for r in sub:
     c=copy.deepcopy(r);c['split']=split;c['evidence']=x.evidence_rows(c,[]);cases.append(c)
  self.assertEqual(len(cases),16)
  with tempfile.TemporaryDirectory() as t, patch.object(x,'OUT',pathlib.Path(t)):
   x.dump(x.OUT/'prepared.lock.json',{'fixture':'not research'});calls=[]
   def fake_api(path,payload=None):
    self.assertEqual(path,'/api/chat');q=json.loads(payload['messages'][1]['content']);self.assertEqual(set(q['query']),{'date','states','counties'});self.assertNotIn('gold',q);self.assertNotIn('reported_type',q)
    if q['query']['date'][:4] in ('2021','2022'):self.assertTrue((x.OUT/'frozen_policy.json').is_file())
    p={'p_weather':.6,'ids':[]}
    if 'retrieve' in payload['format']['properties']:p['retrieve']='all'
    calls.append(q);return {'message':{'content':json.dumps(p)},'prompt_eval_count':10,'eval_count':5}
   with patch.object(x,'api',side_effect=fake_api):
    summary=x.evaluate(cases,{'fixture':'stub only'});self.assertEqual(summary['n_test'],8);self.assertEqual(summary['evaluation_rows'],12*len(x.METHODS));self.assertEqual(len(calls),12*5)
   self.assertTrue((x.OUT/'metrics.csv').is_file());self.assertTrue((x.OUT/'AUTHOR_REVIEW.html').is_file());review=x.read(x.OUT/'human_review_blinded.json');self.assertTrue(review);self.assertTrue(all('gold' not in r and 'method' not in r for r in review));self.assertEqual(len(review),26)
   with patch.object(x,'api',side_effect=AssertionError('Should resume entirely from cache')):
    self.assertEqual(x.evaluate(cases,{'fixture':'stub only'}),summary)
 def test_actual_archive_counts_and_years(self):
  r=x.read(x.INPUT/'older_contexts.json');self.assertEqual(len(r),208);self.assertEqual(sum(c['split']=='development' for c in r),155);self.assertEqual(sum(c['split']=='calibration' for c in r),53);self.assertEqual(len(x.read(x.INPUT/'excluded_dates.json')),50)
if __name__=='__main__':unittest.main()
