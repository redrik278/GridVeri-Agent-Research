import unittest,tempfile,threading,pathlib,urllib.request,urllib.error,json,time
from gridveri_studio.core import Studio,Store,investigate
from gridveri_studio.server import App,make_server
from gridveri_v7 import campaign as v
class HTTPTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  s=Studio(pathlib.Path(__file__).resolve().parents[1]);s.check_models=lambda:s.config['models'];cls.c=next(c for c in s.cases if c['split']=='test' and len(c['ranked'])>=4);cls.temp=tempfile.TemporaryDirectory()
  def ask(model,prompt,schema):
   if model==v.MODEL:
    ids=schema['properties']['ids']['items'].get('enum',[]);return {'label':'weather' if ids else 'uncertain','ids':ids[:1]},[]
   return {'verdict':'accept','retrieve':'weather' if 'weather' in schema['properties']['retrieve']['enum'] else 'none'},[]
  cls.app=App(s,Store(pathlib.Path(cls.temp.name)),lambda c,p,g,emit:investigate(c,p,g,emit,asker=ask,unload=lambda m:None));cls.server=make_server(cls.app);cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start();cls.url=f'http://127.0.0.1:{cls.server.server_port}';cls.op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
 @classmethod
 def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.temp.cleanup()
 def req(self,path,data=None,token=True):
  headers={'X-Studio-Token':self.app.token} if token else {};r=urllib.request.Request(self.url+path,data=json.dumps(data).encode() if data is not None else None,headers=headers);return self.op.open(r,timeout=5)
 def get(self,path):return json.load(self.req(path))
 def test_ui_and_assets_served(self):
  self.assertIn(b'GridVeri',self.req('/').read());self.assertIn(b'renderResult',self.req('/studio.js').read());self.assertIn(b'.panel',self.req('/studio.css').read())
 def test_read_only_case_and_metrics(self):
  self.assertEqual(len(self.get('/api/info')['metrics']),10);a=self.get('/api/cases?q='+self.c['id']);self.assertEqual(len(a),1);self.assertNotIn('gold',self.get('/api/case?id='+self.c['id']))
 def test_replay_and_live_export(self):
  r=json.load(self.req('/api/replay',{'id':self.c['id']}));self.assertEqual(r['result']['mode'],'archived');self.assertIn('unverified',json.load(self.req('/api/question',{'id':r['report_id'],'question':'attribution'}))['answer']);self.assertEqual(self.get('/api/report?id='+r['report_id']+'&download=1')['mode'],'archived')
  jid=json.load(self.req('/api/run',{'id':self.c['id']}))['job_id'];deadline=time.monotonic()+5
  while time.monotonic()<deadline:
   j=self.get('/api/job?id='+jid)
   if j['status']!='running':break
   time.sleep(.05)
  self.assertEqual(j['status'],'complete',j.get('error'));self.assertTrue(any(e['stage']=='additional_retrieval' for e in j['events']));self.assertEqual(self.get('/api/report?id='+j['report_id'])['mode'],'live');self.assertGreaterEqual(len(self.get('/api/history')),2)
 def test_token_and_path_validation(self):
  with self.assertRaises(urllib.error.HTTPError) as e:self.req('/api/run',{'id':self.c['id']},False)
  self.assertEqual(e.exception.code,403)
  with self.assertRaises(urllib.error.HTTPError):self.get('/api/report?id=../config')
