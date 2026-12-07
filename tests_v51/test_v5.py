import unittest, tempfile, pathlib
from gridveri_v51 import benchmark as b, engine as e
class Tests(unittest.TestCase):
 def test_label(self):
  self.assertEqual(b.category('Severe Weather - Thunderstorms'),'weather')
  self.assertEqual(b.category('Equipment Failure'),'non_weather')
  self.assertIsNone(b.category('Unknown'))
  self.assertIsNone(b.category('Severe Weather; Equipment Failure'))
 def test_states(self):
  self.assertEqual(b.decode_states('TX, OK'),['OKLAHOMA','TEXAS'])
  self.assertEqual(b.decode_states('Washington County'),[])
 def test_conflicting_overlap(self):
  a={'date':'2022-01-01','states':['TEXAS'],'gold':'weather','id':'a'}
  c={'date':a['date'],'states':['TEXAS','OKLAHOMA'],'gold':'non_weather','id':'c'}
  self.assertEqual(b.deduplicate([a,c]),[])
 def test_gate_single_class(self):
  rows=[{'split':'test','gold':'weather','date':'2022-01-01'}]*100
  self.assertFalse(b.audit(rows)['pass'])
 def test_gate_adequate(self):
  rows=[]
  for split,year,n in [('development',2019,20),('calibration',2020,20),('test',2022,40)]:
   for label in ['weather','non_weather']:
    for i in range(n):rows.append({'split':split,'gold':label,'date':f'{year}-{i%12+1:02d}-{i//12+1:02d}'})
  self.assertTrue(b.audit(rows)['pass'])
 def test_sample_determinism(self):
  rows=[{'split':'test','gold':x,'date':f'2022-01-{i+1:02d}','id':f'{x}{i}'} for x in ['weather','non_weather'] for i in range(12)]
  self.assertEqual(b.sample(rows),b.sample(list(reversed(rows))))
 def test_no_label_in_context(self):
  c={'date':'2022-01-01','states':['TEXAS'],'gold':'SECRET','reported_type':'SECRET','evidence':{'local':[]}}
  self.assertNotIn('SECRET',str(e.public(c)))
 def test_quote(self):
  av={'n':{'id':'n','text':'Wind damaged trees.'}}
  self.assertTrue(e.verify({'label':'weather','citations':[{'id':'n','quote':'damaged trees'}]},av)['quote_valid'])
  self.assertFalse(e.verify({'label':'weather','citations':[{'id':'n','quote':'imaginary text'}]},av)['quote_valid'])
 def test_nonweather_guard(self):
  av={'n':{'id':'n','text':'equipment malfunction'}}
  self.assertEqual(e.verify({'label':'non_weather','citations':[{'id':'n','quote':'equipment malfunction'}]},av)['label'],'non_weather')
 def test_empty_quote(self):
  self.assertEqual(e.verify({'label':'weather','citations':[{'id':'n','quote':''}]},{'n':{'text':'wind'}})['label'],'uncertain')
 def test_numeric_scope(self):
  a={'a':{'peak':123},'b':{'peak':130},'c':{'peak_demand_mw':1000}}
  self.assertEqual(e.peak(a),130)
  self.assertIsNone(e.peak({'a':{'peak_demand_mw':1000}}))
 def test_930(self):
  rows=[('A','2022-01-01 01:00',10,8),('B','2022-01-01 01:00',20,21),('A','2022-01-01 02:00',15,9)]
  x=b.grid_summary(rows)['2022-01-01']
  self.assertEqual(x['max_reported_demand_mw'],30)
  self.assertEqual(x['hours_observed'],2)
 def test_duplicate_930(self):
  with self.assertRaises(ValueError):b.grid_summary([('A','2022-01-01 01:00',10,8),('A','2022-01-01 01:00',20,8)])
 def test_inference_matched(self):
  c={'date':'2022-01-01','states':['TEXAS'],'evidence':{'local':[],'wide':[{'id':'N','text':'wind damaged trees'}],'outage':[],'grid':[]}}
  def fake(model,prompt,schema):
   if 'action' in schema['properties']:return {'action':'wide'},{'prompt_tokens':1,'output_tokens':1}
   return {'label':'weather','citations':[{'id':'N','quote':'wind damaged trees'}],'reason':'coincidence','peak':None},{'prompt_tokens':1,'output_tokens':1}
  x=e.infer(c,'test','adaptive',fake);self.assertEqual(x['tools'],['local','wide']);self.assertEqual(x['label'],'weather')
  self.assertEqual(x['llm_calls'],2)
if __name__=='__main__':unittest.main()
