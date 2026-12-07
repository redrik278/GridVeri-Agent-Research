import unittest
from gridveri_v7 import campaign as v

class V7Tests(unittest.TestCase):
 def test_fresh_dates_exclude_both_prior_test_sets(self):
  rows=[{'date':'2022-01-01','split':'test'},{'date':'2022-01-02','split':'test'},{'date':'2022-01-03','split':'test'}]
  self.assertEqual([r['date'] for r in v.fresh_test(rows,{'2022-01-01','2022-01-02'})],['2022-01-03'])
 def test_nrc_parses_event_date_not_notification_date(self):
  html='<main>Power Reactor <b>Event Number:</b> 12345 Facility: Example Region: 4 State: TX Notification Date: 01/07/2022 Event Date: 01/06/2022 Event Text: Generator tripped after equipment failure. <h2>Non Power Reactor</h2> Event Number: 12346 Facility: Other State: MD Event Date: 01/06/2022 Event Text: Lost gauge.</main>'
  r=v.parse_nrc(html,'https://www.nrc.gov/example','sha');self.assertEqual(len(r),1);self.assertEqual(r[0]['date'],'2022-01-06');self.assertEqual(r[0]['state'],'TEXAS');self.assertNotIn('Lost gauge',r[0]['text'])
 def test_nrc_retracted_excluded(self):
  html='Power Reactor Event Number: 12345 Facility: X Region: 4 State: TX Event Date: 01/06/2022 Event Text: Generator trip. This event notification is retracted.'
  self.assertEqual(v.parse_nrc(html,'url','sha'),[])
 def test_nrc_match_exact_state_and_date(self):
  case={'date':'2022-01-06','states':['TEXAS']};r={'id':'NRC:1','date':'2022-01-06','state':'TEXAS','text':'Generator tripped.'}
  self.assertEqual([x['id'] for x in v.match_nrc(case,[r,dict(r,id='NRC:2',date='2022-01-07'),dict(r,id='NRC:3',state='OHIO')])],['NRC:1'])
 def test_safe_query(self):
  case={'date':'2022-01-06','states':['TEXAS'],'counties':{},'gold':'SECRET','reported_type':'SECRET','reported_customers':999,'source_area_raw':'SECRET'}
  self.assertNotIn('SECRET',str(v.query(case)));self.assertNotIn('reported_customers',v.query(case))
 def test_no_fabricated_citation(self):
  self.assertFalse(v.valid_choice({'label':'weather','ids':['FAKE']},[{'id':'N','text':'Wind knocked down a power line.'}]))
 def test_nonweather_gate_requires_positive_nonweather_context(self):
  w={'id':'W','source':'NOAA Storm Events','scope':'state_day','text':'Wind knocked down power lines.'}
  n={'id':'N','source':'NRC Event Notification','scope':'reactor_state_day','text':'Generator tripped following an equipment failure.'}
  self.assertFalse(v.context_support('non_weather',[w]));self.assertTrue(v.context_support('non_weather',[n]));self.assertFalse(v.context_support('weather',[n]))
 def test_fusion_can_fall_back_to_classifier(self):
  self.assertEqual(v.fuse(.2,{'label':'weather','critic_ok':False,'context_ok':True},.5),.2)
  self.assertEqual(v.fuse(.2,{'label':'weather','critic_ok':True,'context_ok':True},0),.2)
 def test_selective_no_false_causal_claim(self):
  ag={'label':'weather','critic_ok':True,'context_ok':True,'citations':[{'id':'W','quote':'Wind knocked down power lines.'}]}
  r=v.selective(.9,ag,.7);self.assertEqual(r['label'],'weather');self.assertEqual(r['incident_attribution'],'unverified')
  self.assertEqual(v.selective(.2,ag,.7)['label'],'uncertain')
 def test_calibration_ties_prefer_no_agent(self):
  rows=[{'gold':'weather','p':.8,'agent':{'label':'weather','critic_ok':True,'context_ok':True}},{'gold':'non_weather','p':.2,'agent':{'label':'non_weather','critic_ok':True,'context_ok':True}}]
  self.assertEqual(v.calibrate(rows)['weight'],0)
 def test_failed_coverage_is_explicit(self):
  rows=[{'gold':'weather','p':.8,'agent':{'label':'uncertain','critic_ok':False,'context_ok':False}},{'gold':'non_weather','p':.2,'agent':{'label':'uncertain','critic_ok':False,'context_ok':False}}]
  self.assertFalse(v.calibrate(rows)['coverage_gate_met'])
 def test_index_only_official_daily_reports(self):
  html='<a href="/reading-rm/doc-collections/event-status/event/2022/20220106en.html">a</a><a href="https://evil.example/20220107en">b</a><a href="/20210105en">c</a>'
  self.assertEqual(list(v.index_links(html,'https://www.nrc.gov/reading-rm/doc-collections/event-status/event/2022/index',2022)),['2022-01-06'])


class IntegrationTests(unittest.TestCase):
 def make_case(self):
  w=lambda i:{'id':'W'+str(i),'state':'TEXAS','source':'NOAA Storm Events','scope':'state_day','text':'Storm knocked down power lines.','date':'2022-01-06'}
  n=lambda i:{'id':'N'+str(i),'state':'TEXAS','source':'NRC Event Notification','scope':'reactor_state_day','text':'Generator tripped following an equipment failure.','date':'2022-01-06'}
  return {'id':'case','date':'2022-01-06','states':['TEXAS'],'counties':{'TEXAS':[]},'gold':'SECRET_GOLD','reported_type':'SECRET_CATEGORY','reported_customers':999999,'evidence':{'outage':[],'grid':[],'local':[],'wide':[]},'ranked':[w(i) for i in range(4)],'nrc':[n(i) for i in range(4)]}
 def test_retrieval_and_critic_pipeline(self):
  c=self.make_case();prompts=[]
  def propose(model,prompt,schema):prompts.append(prompt);return {'label':'non_weather','ids':['N0']},[]
  def crit(model,prompt,schema):prompts.append(prompt);return {'verdict':'uncertain','retrieve':'reactor'},[]
  p=v.proposal(c,v.packet(c),asker=propose);self.assertEqual(p['label'],'non_weather')
  q=v.critique(c,p,v.remaining_records(c,p),asker=crit)
  additional=v.requested_records(c,p,q['retrieve']);self.assertEqual([r['id'] for r in additional],['N2','N3']);self.assertNotIn('SECRET',str(prompts));self.assertNotIn('999999',str(prompts))
  def revise(model,prompt,schema):return {'label':'non_weather','ids':['N2']},[]
  r=v.proposal(c,p['records']+additional,revision=True,prior={'label':p['label'],'ids':p['ids']},crit={'verdict':q['verdict'],'retrieve':q['retrieve']},asker=revise)
  f=v.critique(c,r,[],final=True,asker=lambda *args:({'verdict':'accept','retrieve':'none'},[]))
  a=v.final_agent(r,f);self.assertTrue(a['critic_ok']);self.assertTrue(a['context_ok']);self.assertEqual(a['citations'][0]['id'],'N2');self.assertEqual(a['incident_attribution'],'unverified')
 def test_bad_ids_turn_into_abstention(self):
  c=self.make_case();p=v.proposal(c,v.packet(c),asker=lambda *args:({'label':'weather','ids':['FAKE']},[]));self.assertFalse(p['validation_ok']);self.assertEqual(p['label'],'uncertain');self.assertEqual(p['ids'],[])
 def test_checkpoint_reuses_result_and_does_not_rerun(self):
  import tempfile,pathlib
  from unittest.mock import patch
  c=self.make_case()
  with tempfile.TemporaryDirectory() as td,patch.object(v,'OUT',pathlib.Path(td)):
   r=v.cache_step(c,'stage',lambda:{'label':'weather'})
   s=v.cache_step(c,'stage',lambda: self.fail('rerun'))
   self.assertEqual(r,s);self.assertEqual(s['status'],'ok')
 def test_score_and_review_export_blank(self):
  import tempfile,pathlib,csv
  from unittest.mock import patch
  c=self.make_case();c.update(split='test',gold='non_weather');ag={'label':'non_weather','critic_ok':True,'context_ok':True,'citations':[{'id':'N0','quote':c['nrc'][0]['text']}],'records':v.packet(c),'incident_attribution':'unverified'}
  x={'label':'non_weather','ids':['N0'],'records':v.packet(c),'status':'ok','validation_ok':True}
  row={'id':c['id'],'date':c['date'],'split':'test','gold':c['gold'],'probs':{'v6_logistic':.4,'v7_numeric_logistic':.4,'v7_text_logistic':.4},'keyword':'weather','v6_hybrid_prob':.4,'v6_status':'ok','static_no_nrc':x,'static':x,'agent':ag,'agent_status':'ok','peak_fields':v.v6.peak_fields([])}
  gate={'base_method':'v6_logistic','weight':.5,'threshold':.6};scored=v.score([row],gate)
  self.assertEqual(len(scored),len(v.METHODS));self.assertEqual(set(r['method'] for r in scored),set(v.METHODS))
  with tempfile.TemporaryDirectory() as td,patch.object(v,'OUT',pathlib.Path(td)):
   v.review_export([c],[row],scored)
   with open(pathlib.Path(td)/'human_review_BLINDED.csv') as f:rs=list(csv.DictReader(f))
   self.assertEqual(len(rs),4);self.assertTrue(all(not r['reviewer_decision'] and not r['notes'] and 'gold' not in r for r in rs))

if __name__=='__main__':unittest.main()
