import unittest,tempfile,pathlib,json
from gridveri_studio.core import Studio, public_case, investigate, Store, search_cases, answer_question
from gridveri_v7 import campaign as v
ROOT=pathlib.Path(__file__).resolve().parents[1]
class StudioTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.s=Studio(ROOT);cls.c=next(c for c in cls.s.cases if len(c['ranked'])>=4)
 def test_dataset_and_metrics(self):
  self.assertEqual(len(self.s.cases),128); self.assertEqual(len(self.s.metrics),10); self.assertEqual(self.s.gate['weight'],0)
 def test_search(self):
  self.assertTrue(any(c['id']==self.c['id'] for c in search_cases(self.s.cases,self.c['date']+' '+self.c['states'][0])));self.assertEqual(search_cases(self.s.cases,'2099-01-01'),[])
 def test_public_case_no_targets(self):
  self.assertEqual(set(public_case(self.c)),{'id','date','states','counties','ranked','nrc','evidence'})
 def test_real_pipeline_with_fake_model(self):
  c=public_case(self.c);calls=[]
  def ask(model,prompt,schema):
   calls.append(model)
   if model==v.MODEL:return {'label':'weather','ids':[schema['properties']['ids']['items']['enum'][0]]},[]
   return {'verdict':'accept','retrieve':'weather' if 'weather' in schema['properties']['retrieve']['enum'] else 'none'},[]
  trace=[];r=investigate(c,self.s.probs(c),self.s.gate,lambda *x:trace.append(x),asker=ask,unload=lambda m:None)
  self.assertEqual(len(calls),4);self.assertTrue(r['revised']);self.assertEqual(r['hybrid']['prob_weather'],r['baseline']['prob_weather']);self.assertEqual(r['incident_attribution'],'unverified');self.assertTrue(any(x[0]=='revision' for x in trace))
 def test_invalid_citation_abstains(self):
  c=public_case(self.c)
  def ask(model,prompt,schema):return ({'label':'weather','ids':['FAKE']} if model==v.MODEL else {'verdict':'accept','retrieve':'none'}),[]
  r=investigate(c,self.s.probs(c),self.s.gate,lambda *x:None,asker=ask,unload=lambda m:None);self.assertEqual(r['agent']['label'],'uncertain');self.assertEqual(r['selective']['label'],'uncertain')
 def test_archive_separate(self):
  c=next(c for c in self.s.cases if c['split']=='test');r=self.s.archive(c['id']);self.assertEqual(r['mode'],'archived');self.assertEqual(len(r['comparison']),10);self.assertNotIn('gold',json.dumps(r))
 def test_grounded_followup(self):
  r=self.s.archive(next(c for c in self.s.cases if c['split']=='test')['id']); self.assertIn('0.0',answer_question(r,'fusion'));self.assertIn('unverified',answer_question(r,'attribution'));
  with self.assertRaises(ValueError):answer_question(r,'invent future outage')
 def test_store_roundtrip(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(pathlib.Path(d));i=s.save({'mode':'live','id':'x'});self.assertEqual(s.get(i)['id'],'x');self.assertEqual(len(s.list()),1)
   with self.assertRaises(ValueError):s.get('../config')
 def test_digest_mismatch(self):
  with self.assertRaises(RuntimeError):self.s.check_models({'models':[]})
if __name__=='__main__':unittest.main()
