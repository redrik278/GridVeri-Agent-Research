import argparse,datetime,json,os,pathlib,secrets,threading,uuid,webbrowser
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs
from .core import Studio,Store,public_case,case_meta,search_cases,investigate,answer_question
ROOT=pathlib.Path(__file__).resolve().parents[1]
class App:
 def __init__(self,studio,store,runner=investigate):self.studio=studio;self.store=store;self.runner=runner;self.jobs={};self.lock=threading.RLock();self.token=secrets.token_hex(32);self.active=None
 def start(self,id):
  c=public_case(self.studio.by[id]);
  with self.lock:
   if self.active:raise RuntimeError('An investigation is already running.')
   jid=uuid.uuid4().hex;self.active=jid;self.jobs[jid]={'status':'running','events':[]}
  def worker():
   def emit(stage,detail):
    with self.lock:self.jobs[jid]['events'].append({'stage':stage,'detail':detail})
   try:
    models=self.studio.check_models();r=self.runner(c,self.studio.probs(c),self.studio.gate,emit);r.update(created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),models=models,cohort_sha256=self.studio.config['cohort_sha256']);rid=self.store.save(r)
    with self.lock:self.jobs[jid].update(status='complete',result=r,report_id=rid)
   except Exception as ex:
    with self.lock:self.jobs[jid].update(status='failed',error=str(ex))
   finally:
    with self.lock:self.active=None
  threading.Thread(target=worker,daemon=True).start();return jid
 def get_job(self,id):
  with self.lock:return json.loads(json.dumps(self.jobs[id]))
 def save_archive(self,id):
  r=self.studio.archive(id);r.update(created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),cohort_sha256=self.studio.config['cohort_sha256']);return self.store.save(r)
def make_server(app,port=0):
 class Handler(BaseHTTPRequestHandler):
  def log_message(self,*args):pass
  def send_data(self,data,status=200,mime='application/json; charset=utf-8',filename=None):
   if not isinstance(data,bytes):data=json.dumps(data,allow_nan=False).encode()
   self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
   if filename:self.send_header('Content-Disposition','attachment; filename="'+filename+'"')
   self.end_headers();self.wfile.write(data)
  def do_GET(self):
   try:
    if self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}':return self.send_data({'error':'Invalid host'},403)
    u=urlsplit(self.path);q=parse_qs(u.query);p=u.path;s=app.studio
    if p=='/':return self.send_data((ROOT/'gridveri_studio/ui.html').read_bytes(),mime='text/html; charset=utf-8')
    if p in ('/studio.js','/studio.css'):return self.send_data((ROOT/'gridveri_studio'/p[1:]).read_bytes(),mime='application/javascript' if p.endswith('.js') else 'text/css')
    if p=='/api/info':return self.send_data({'token':app.token,'count':len(s.cases),'metrics':s.metrics,'gate':s.gate,'models':list(s.config['models']),'archived_count':len(s.arch)})
    if p=='/api/cases':return self.send_data([case_meta(c) for c in search_cases(s.cases,q.get('q',[''])[0])])
    if p=='/api/case':return self.send_data({**public_case(s.by[q['id'][0]]),'archived_available':q['id'][0] in s.arch})
    if p=='/api/job':return self.send_data(app.get_job(q['id'][0]))
    if p=='/api/history':return self.send_data(app.store.list())
    if p=='/api/report':return self.send_data(app.store.get(q['id'][0]),filename='GridVeri_'+q['id'][0]+'.json' if 'download' in q else None)
    if p=='/api/models':
     try:return self.send_data({'ready':True,'models':s.check_models()})
     except Exception as ex:return self.send_data({'ready':False,'error':str(ex)})
    return self.send_data({'error':'Not found'},404)
   except (KeyError,ValueError,FileNotFoundError) as ex:return self.send_data({'error':str(ex)},400)
   except Exception as ex:return self.send_data({'error':str(ex)},500)
  def do_POST(self):
   try:
    if self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}' or self.headers.get('Origin') not in (None,f'http://127.0.0.1:{self.server.server_port}') or not secrets.compare_digest(self.headers.get('X-Studio-Token',''),app.token):return self.send_data({'error':'Invalid request token or origin'},403)
    n=int(self.headers.get('Content-Length','0'))
    if not 0<n<=8192:raise ValueError('Invalid body length')
    req=json.loads(self.rfile.read(n));id=req['id']
    if self.path=='/api/question':return self.send_data({'answer':answer_question(app.store.get(id),req['question'])})
    if self.path=='/api/run':return self.send_data({'job_id':app.start(id)},202)
    if self.path=='/api/replay':
     rid=app.save_archive(id);return self.send_data({'result':app.store.get(rid),'report_id':rid})
    return self.send_data({'error':'Not found'},404)
   except (KeyError,ValueError,TypeError) as ex:return self.send_data({'error':str(ex)},400)
   except RuntimeError as ex:return self.send_data({'error':str(ex)},409)
   except Exception as ex:return self.send_data({'error':str(ex)},500)
 return ThreadingHTTPServer(('127.0.0.1',port),Handler)
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=53075);parser.add_argument('--no-browser',action='store_true');args=parser.parse_args();app=App(Studio(ROOT),Store(ROOT/'studio_runs'));server=make_server(app,args.port);url=f'http://127.0.0.1:{server.server_port}/';print('GridVeri Research Studio:',url,flush=True);print('New reports: '+str(ROOT/'studio_runs'),flush=True)
 if not args.no_browser:webbrowser.open(url)
 try:server.serve_forever()
 except KeyboardInterrupt:pass
 finally:server.server_close()
if __name__=='__main__':main()
