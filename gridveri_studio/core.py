"""Read-only adapter to the original V7 campaign; no evaluation writes."""
import csv,datetime,hashlib,json,pathlib,re,uuid
from gridveri_v7 import campaign as v

def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def public_case(c):return {k:c[k] for k in ('id','date','states','counties','ranked','nrc','evidence')}
def search_cases(cases,q):
 tokens=q.upper().replace(',',' ').replace(';',' ').split()
 return [c for c in cases if all(t in (c['date']+' '+ ' '.join(c['states'])+' '+c['id']).upper() for t in tokens)]
def case_meta(c):return {k:c[k] for k in ('id','date','states','counties','split')}
def investigate(c,probs,gate,emit,asker=v.ask_json,unload=v.unload):
 c=public_case(c);trace=[]
 def event(stage,detail):trace.append({'stage':stage,'detail':detail});emit(stage,detail)
 def call(model,fn):
  try:return fn()
  finally:unload(model)
 initial=v.packet(c);event('retrieval',{'records':initial,'numerical':v.numeric_context(c)})
 event('proposal_running',{'model':v.MODEL})
 p=call(v.MODEL,lambda:v.proposal(c,initial,asker=asker));event('proposal',p)
 event('critic_running',{'model':v.CRITIC});crit=call(v.CRITIC,lambda:v.critique(c,p,v.remaining_records(c,p),asker=asker));event('critic',crit)
 extra=v.requested_records(c,p,crit['retrieve']);revised=bool(extra)
 if extra:
  event('additional_retrieval',{'records':extra,'action':crit['retrieve']});event('revision_running',{'model':v.MODEL})
  p=call(v.MODEL,lambda:v.proposal(c,p['records']+extra,revision=True,prior={k:p[k] for k in ('label','ids')},crit={k:crit[k] for k in ('verdict','retrieve')},asker=asker));event('revision',p)
  event('final_critic_running',{'model':v.CRITIC});crit=call(v.CRITIC,lambda:v.critique(c,p,[],final=True,asker=asker));event('final_critic',crit)
 ag=v.final_agent(p,crit);base=probs[gate['base_method']];hy=v.fuse(base,ag,gate['weight']);sel=v.selective(hy,ag,gate['threshold']);event('verification',{'critic_ok':ag['critic_ok'],'context_ok':ag['context_ok'],'fusion_weight':gate['weight'],'coverage_gate_met':gate['coverage_gate_met']})
 return {'mode':'live','case':{k:c[k] for k in ('id','date','states','counties')},'agent':{**ag,'raw_label':ag['label'],'label':ag['label'] if ag['critic_ok'] and ag['context_ok'] else 'uncertain'},'baseline':{'method':gate['base_method'],'label':v.label(base),'prob_weather':base},'hybrid':{'label':v.label(hy),'prob_weather':hy,'weight':gate['weight']},'selective':sel,'probs':probs,'revised':revised,'trace':trace,'numeric':v.numeric_context(c),'peak':v.v6.peak_fields(c['evidence']['outage']),'incident_attribution':'unverified','coverage_gate_met':gate['coverage_gate_met']}
class Studio:
 def __init__(self,root):
  self.root=pathlib.Path(root);p=self.root/'results_v7';self.config=read(p/'config.json');self.gate=read(p/'calibration_gate.json')
  if sha(p/'cohort.json')!=self.config['cohort_sha256']:raise RuntimeError('Frozen V7 cohort hash mismatch')
  for name,digest in self.config['code'].items():
   if sha(self.root/name)!=digest:raise RuntimeError('Frozen V7 code mismatch: '+name)
  v6conf=p.parent/'results_v6/config.json'
  if v6conf.exists():
   if sha(v6conf)!=self.config['prior']['v6_config_sha256']:raise RuntimeError('Frozen V6 config mismatch')
   for name,digest in read(v6conf)['code'].items():
    if sha(self.root/name)!=digest:raise RuntimeError('Frozen V6 code mismatch: '+name)
  self.cases=read(p/'cohort.json');self.by={c['id']:c for c in self.cases};self.clfs=v.Classifiers([c for c in self.cases if c['split']=='development'])
  with (p/'metrics.csv').open(newline='') as f:self.metrics=[r for r in csv.DictReader(f) if r['split']=='test']
  self.trials=read(p/'trials.json');self.arch={r['id']:r for name in ('calibration_cases.json','test_cases.json') if (p/name).exists() for r in read(p/name)}
 def probs(self,c):return self.clfs.probs(public_case(c))
 def check_models(self,tags=None):
  tags=v.api('/api/tags') if tags is None else tags;actual={x['name']:x['digest'] for x in tags['models']};expected=self.config['models'];missing=[m for m,h in expected.items() if actual.get(m)!=h]
  if missing:raise RuntimeError('Missing or changed pinned models: '+', '.join(missing)+'. Archived replay is still available.')
  return {m:actual[m] for m in expected}
 def archive(self,id):
  c=self.by[id];r=self.arch.get(id);rows=[{k:x[k] for k in ('method','label','status') if k in x} for x in self.trials if x['id']==id]
  if not r:raise ValueError('No archived inference for this development case; run the live agent instead.')
  ag=r['agent'];sel=v.selective(v.fuse(r['probs'][self.gate['base_method']],ag,self.gate['weight']),ag,self.gate['threshold']);p=r['probs'][self.gate['base_method']];hy=v.fuse(p,ag,self.gate['weight'])
  return {'mode':'archived','case':case_meta(c),'agent':{**ag,'raw_label':ag['label'],'label':ag['label'] if ag['critic_ok'] and ag['context_ok'] else 'uncertain'},'baseline':{'method':self.gate['base_method'],'label':v.label(p),'prob_weather':p},'hybrid':{'label':v.label(hy),'prob_weather':hy,'weight':self.gate['weight']},'selective':sel,'numeric':v.numeric_context(c),'peak':r['peak_fields'],'comparison':rows,'revised':r['revised'],'trace':[],'incident_attribution':'unverified','coverage_gate_met':self.gate['coverage_gate_met']}
class Store:
 def __init__(self,folder):self.folder=pathlib.Path(folder);self.folder.mkdir(parents=True,exist_ok=True)
 def save(self,result):
  id=uuid.uuid4().hex;p=self.folder/(id+'.json');tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(result,indent=2,allow_nan=False));tmp.replace(p);return id
 def get(self,id):
  if not re.fullmatch('[a-f0-9]{32}',id):raise ValueError('Invalid report ID')
  return read(self.folder/(id+'.json'))
 def list(self):
  out=[]
  for p in sorted(self.folder.glob('*.json'),key=lambda x:x.stat().st_mtime,reverse=True):
   if re.fullmatch('[a-f0-9]{32}',p.stem):
    r=read(p);out.append({'id':p.stem,'case':r.get('case',{}),'mode':r.get('mode'),'created_at':r.get('created_at')})
  return out

def answer_question(r,question):
 """Grounded follow-up answers from saved execution facts, not a new LLM call."""
 ag=r['agent'];h=r['hybrid'];s=r['selective'];p=r['peak'];b=r['baseline']
 answers={
  'prediction':f"Verified agent: {ag['label']}; raw proposal: {ag['raw_label']}. Selective decision: {s['label']}. {s['reason']}",
  'fusion':f"The frozen calibration selected an agent weight of {h['weight']}. The conventional baseline predicts {b['label']} with P(weather)={b['prob_weather']:.4f}; the hybrid predicts {h['label']} with P(weather)={h['prob_weather']:.4f}. A zero weight means the agent cannot change the hybrid result.",
  'evidence':f"The final agent selected {len(ag['citations'])} narrative citations: "+(', '.join(x['id'] for x in ag['citations']) or 'none')+'. The quoted text appears in the report. These sources do not establish incident-specific causation.',
  'attribution':'Incident-specific attribution remains unverified. Same-day geographical overlap, weather narratives and observed outage aggregates cannot alone establish the reported incident cause.',
  'peak':f"The structured peak is {p['peak']} {p['peak_unit']} ({p['peak_scope']}). It is not an incident-specific total or customer-hours.",
  'critic':f"Critic acceptance: {ag['critic_ok']}; contextual gate: {ag['context_ok']}; additional revision: {r['revised']}. These are recorded system decisions, not independent human validation."
 }
 if question not in answers:raise ValueError('Unsupported follow-up question')
 return answers[question]
