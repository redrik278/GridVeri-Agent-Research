import unittest,json
from unittest.mock import patch
from gridveri_v51 import ollama as o,engine as e
class RepairTests(unittest.TestCase):
 def test_truncated_json_is_retried_with_larger_budget(self):
  replies=iter([{'message':{'content':'{"action":"wi'},'done_reason':'length','eval_count':240,'prompt_eval_count':20},{'message':{'content':'{"action":"wide"}'},'done_reason':'stop','eval_count':8,'prompt_eval_count':20}]); caps=[]
  def fake(path,payload):
   caps.append(payload['options']['num_predict']);return next(replies)
  with patch.object(o,'api',side_effect=fake):x,u=o.ask('m','p',{})
  self.assertEqual(x,{'action':'wide'});self.assertEqual(caps,[240,768]);self.assertEqual(u['output_tokens'],248);self.assertEqual(len(u['attempts']),2)
 def test_valid_first_response_not_retried(self):
  with patch.object(o,'api',return_value={'message':{'content':'{"action":"finish"}'},'eval_count':6}) as p:x,u=o.ask('m','p',{})
  self.assertEqual(p.call_count,1);self.assertEqual(len(u['attempts']),1)
 def test_exhausted_malformed_output_is_error_not_prediction(self):
  with patch.object(o,'api',return_value={'message':{'content':'{"action":"wi'},'eval_count':240}) as p:
   with self.assertRaises(o.ResponseError) as cm:o.ask('m','p',{})
  self.assertEqual(p.call_count,3);self.assertEqual(len(cm.exception.attempts),3)
 def test_non_object_is_retried(self):
  with patch.object(o,'api',side_effect=[{'message':{'content':'[]'}},{'message':{'content':'{"action":"finish"}'}}]):x,u=o.ask('m','p',{})
  self.assertEqual(x['action'],'finish');self.assertEqual(len(u['attempts']),2)
 def test_usage_counts_physical_calls(self):
  c={'date':'2022-01-01','states':['TEXAS'],'evidence':{'local':[],'wide':[],'outage':[],'grid':[]}}
  def fake(*a):return {'label':'uncertain','citations':[],'peak':None,'reason':'none'},{'prompt_tokens':12,'output_tokens':25,'attempts':[{'status':'invalid_json'},{'status':'ok'}]}
  x=e.infer(c,'m','direct',fake);self.assertEqual(x['llm_calls'],2);self.assertEqual(x['logical_llm_calls'],1);self.assertEqual(x['tokens'],37)

class MigrationTests(unittest.TestCase):
 def test_seed_is_idempotent_and_does_not_import_failed_records(self):
  import sqlite3
  from gridveri_v51.recovery import seed
  db=sqlite3.connect(':memory:');db.execute('CREATE TABLE trials(split TEXT,model TEXT,method TEXT,id TEXT,payload TEXT,PRIMARY KEY(model,method,id))')
  base={'split':'development','model':'m','method':'a','llm_calls':1}
  good={**base,'id':'x','status':'ok'};bad={**base,'id':'y','status':'error','error':'JSONDecodeError'}
  seed(db,[good,bad]);seed(db,[good,bad]);self.assertEqual(db.execute('SELECT COUNT(*) FROM trials').fetchone()[0],1)
  self.assertEqual(json.loads(db.execute('SELECT payload FROM trials').fetchone()[0])['origin'],'v5.0_first_pass_success');self.assertEqual(bad['status'],'error')

if __name__=='__main__':unittest.main()
