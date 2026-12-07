import unittest
from gridveri_v6 import campaign as c
class Tests(unittest.TestCase):
 def test_county_not_state(self):
  self.assertEqual(c.geography('Pennsylvania: Bucks County, Delaware County;'),{'PENNSYLVANIA':['BUCKS','DELAWARE']})
 def test_state_only(self):
  self.assertEqual(c.geography('West Virginia: Virginia:'),{'WEST VIRGINIA':[],'VIRGINIA':[]})
 def test_scope(self):
  case={'date':'2022-07-12','states':['MARYLAND'],'counties':{'MARYLAND':['BALTIMORE']}}
  r={'state':'MARYLAND','begin':'2022-07-12','end':'2022-07-12','cz_type':'C','county':'BALTIMORE'}
  self.assertEqual(c.scope(case,r),'county_day')
  self.assertEqual(c.scope(case,dict(r,cz_type='Z')),'state_day')
  self.assertEqual(c.scope(case,dict(r,county='OTHER')),'state_day')
 def test_parse(self):
  row=['July','07/12/2022',0.5,'07/13/2022',0,'Maryland: Baltimore County;','RF','SECRET','Severe Weather',0,100]
  r=c.parse_row(row,2022,2,0)
  self.assertEqual(r['gold'],'weather');self.assertEqual(r['counties'],{'MARYLAND':['BALTIMORE']})
  self.assertNotIn('SECRET',str(c.public(dict(r,evidence={},ranked=[]))))
  self.assertNotIn('gold',c.public(dict(r,evidence={},ranked=[])))
 def test_exclusion(self):
  rows=[{'date':'2022-01-01','split':'test'},{'date':'2022-01-02','split':'test'},{'date':'2019-01-01','split':'development'}]
  self.assertEqual(len(c.fresh(rows,{'2022-01-01'})),2)
 def test_gate_no_cause(self):
  r={'id':'N','text':'Wind blew down power lines.','scope':'county_day'}
  a=c.decision(.9,'weather',[r],['N'],.7)
  self.assertEqual(a['label'],'weather');self.assertEqual(a['incident_attribution'],'unverified');self.assertEqual(a['citations'][0]['quote'],r['text'])
  self.assertEqual(c.decision(.9,'weather',[r],['made-up'],.7)['label'],'uncertain')
  self.assertEqual(c.decision(.9,'non_weather',[r],['N'],.7)['label'],'uncertain')
 def test_peak_unit(self):
  self.assertEqual(c.peak_fields([{'peak':181286,'observed_customer_hours':443619.5}]),{'peak':181286,'peak_unit':'customers','peak_scope':'maximum observed state-day UTC peak; not incident total'})
 def test_abstention_metric(self):
  self.assertEqual(c.balanced([{'gold':'weather','label':'uncertain'},{'gold':'non_weather','label':'non_weather'}]),.5)
 def test_weather_gate_rejects_nearby_day(self):
  r={'id':'N','text':'Wind blew down power lines.','scope':'nearby_day'}
  self.assertEqual(c.decision(.9,'weather',[r],['N'],.7)['label'],'uncertain')
 def test_weather_gate_rejects_unrelated_weather(self):
  r={'id':'N','text':'Rain fell on a field.','scope':'county_day'}
  self.assertEqual(c.decision(.9,'weather',[r],['N'],.7)['label'],'uncertain')
 def test_county_ranking(self):
  case={'date':'2022-07-12','states':['MARYLAND'],'counties':{'MARYLAND':['BALTIMORE']}}
  base={'state':'MARYLAND','begin':'2022-07-12','end':'2022-07-12','cz_type':'C','text':'Wind blew down power lines.','episode':'','type':'Thunderstorm Wind'}
  ranked=c.rank(case,[dict(base,id='A',county='OTHER'),dict(base,id='Z',county='BALTIMORE')])
  self.assertEqual([r['id'] for r in ranked],['Z','A'])
 def test_agent_pipeline_mocked_api_boundary(self):
  from unittest.mock import patch
  case={'date':'2022-07-12','states':['MARYLAND'],'counties':{'MARYLAND':['BALTIMORE']},'gold':'SECRET_GOLD','reported_type':'SECRET_CATEGORY','ranked':[{'id':'N','state':'MARYLAND','county':'BALTIMORE','type':'Wind','scope':'county_day','text':'Wind damaged power lines.'}],'evidence':{'outage':[{'peak':123}],'grid':[]}}
  prompts=[]
  def stub(model,prompt,schema):
   prompts.append(prompt)
   return ({'ids':['N']} if 'ids' in schema['properties'] else {'label':'weather'}),{'attempts':[{'status':'ok'}]}
  with patch.object(c,'ask',stub):out=c.agent(c.public(case))
  self.assertEqual(out['critic_label'],'weather');self.assertEqual(len(prompts),3)
  self.assertNotIn('SECRET',str(prompts))
  self.assertEqual(c.decision(.9,out['critic_label'],out['selected_records'],out['ids'],.7)['label'],'weather')
if __name__=='__main__':unittest.main()
