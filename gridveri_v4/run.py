import csv, collections, json, pathlib, sys, traceback, zipfile, hashlib, random, statistics, time, argparse, html
from .data import ROOT,prepare,digest
from .engine import infer,score,api
OUT=ROOT/'results_v4'; ZIP=ROOT/'UPLOAD_THIS_GRIDVERI_V4_RESULTS.zip'
METHODS=['direct','static','static_guarded','fixed_llm','proposed','no_outage','no_guard']
def paired(rows):
 if not rows:return {'delta':None,'ci95':None,'blocks':0}
 blocks=collections.defaultdict(list)
 for r in rows:blocks[r['date'][:7]].append(r['diff'])
 keys=list(blocks);delta=statistics.mean(r['diff'] for r in rows)
 if len(keys)<6:return {'delta':delta,'ci95':None,'blocks':len(keys)}
 rng=random.Random(42); values=[]
 for _ in range(2000):
  a=[x for k in rng.choices(keys,k=len(keys)) for x in blocks[k]];values.append(statistics.mean(a))
 values.sort();return {'delta':delta,'ci95':[values[49],values[1949]],'blocks':len(keys)}
def dump(path,obj):
 tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(obj,indent=2,allow_nan=False));tmp.replace(path)
def export():
 tmp=ZIP.with_suffix('.tmp');
 with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
  for folder in (OUT,ROOT/'gridveri_v4',ROOT/'research_v4',ROOT/'tests_v4'):
   for p in folder.rglob('*'):
    if p.is_file() and '__pycache__' not in p.parts:z.write(p,p.relative_to(ROOT))
  for p in [ROOT/'RUN_GRIDVERI_V4_MAC.sh',ROOT/'README_V4.md',ROOT/'logs/v4_launcher.log']:
   if p.exists():z.write(p,p.relative_to(ROOT))
 tmp.replace(ZIP);print('Upload:',ZIP,flush=True)
def journal(path):
 records={}
 if path.exists():
  with path.open() as f:
   for i,line in enumerate(f):
    try:r=json.loads(line)
    except ValueError:raise RuntimeError(f'Invalid journal at line {i+1}; preserve file and inspect')
    key=(r['model'],r['method'],r['id']);
    if key in records:raise RuntimeError('Duplicate journal key')
    records[key]=r
 return records

def summarize(rows):
 groups=collections.defaultdict(list)
 for r in rows:groups[(r['split'],r['model'],r['method'])].append(r)
 metrics=[]
 for (split,model,method),g in sorted(groups.items()):
  n=len(g); ok=[r for r in g if r['status']=='ok']; answered=[r for r in ok if r['answered']]; true=sum(r['correct'] for r in ok); peaks=[r['peak_abs_error'] for r in ok if r['peak_abs_error'] is not None];weather=[r for r in g if r['gold']=='weather'];other=[r for r in g if r['gold']=='non_weather']; recalls=[sum(r.get('correct',False) for r in a)/len(a) for a in (weather,other) if a];
  metrics.append({'split':split,'model':model,'method':method,'n':n,'errors':n-len(ok),'accuracy_all':true/n,'balanced_accuracy':statistics.mean(recalls) if len(recalls)==2 else None,'weather_n':len(weather),'nonweather_n':len(other),'coverage':len(answered)/n,'selective_accuracy':true/len(answered) if answered else None,'citation_id_valid_rate_answered':sum(r['citation_valid'] for r in answered)/len(answered) if answered else None,'peak_mae_observed':statistics.mean(peaks) if peaks else None,'peak_scored_n':len(peaks),'peak_reference_n':sum(r.get('numeric_available',False) for r in g),'mean_seconds':statistics.mean(r.get('seconds',0) for r in g),'mean_llm_calls':statistics.mean(r.get('llm_calls',0) for r in g),'mean_tokens':statistics.mean(r.get('tokens',0) for r in g)})
 return metrics

def report(rows,cases):
 m=summarize(rows); fields=list(m[0]);
 with (OUT/'metrics.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(m)
 comps=[]; test=[r for r in rows if r['split']=='test']; idx={(r['model'],r['method'],r['id']):r for r in test};
 for model in sorted({r['model'] for r in test if r['model']!='deterministic'}):
  for baseline,bm in [('fixed_llm',model),('static_guarded',model),('fixed_guarded','deterministic'),('keyword','deterministic')]:
   p=[]
   for c in cases:
    if c['split']!='test':continue
    a=idx.get((model,'proposed',c['id']));b=idx.get((bm,baseline,c['id']))
    if a and b:p.append({'date':c['date'],'diff':int(a.get('correct',False))-int(b.get('correct',False))})
   comps.append({'model':model,'baseline':baseline,'n':len(p),**paired(p)})
 dump(OUT/'paired_comparisons.json',comps)
 # Review sheet deliberately leaves semantic human judgments blank.
 with (OUT/'human_review.csv').open('w',newline='') as f:
  cols=['id','model','method','date','predicted','reason','citations','retrieved_records','gold_report_class','review_support','review_contradiction','reviewer_notes'];w=csv.DictWriter(f,fieldnames=cols);w.writeheader(); byid={c['id']:c for c in cases}
  for r in test:
   if r['method']!='proposed' or r['status']!='ok':continue
   c=byid[r['id']];ev=[e for group in c['evidence'].values() for e in group if e['id'] in r['evidence_ids']];w.writerow(dict(id=r['id'],model=r['model'],method=r['method'],date=r['date'],predicted=r['label'],reason=r['reason'],citations=json.dumps(r['citations']),retrieved_records=json.dumps(ev),gold_report_class=r['gold']))
 lines=['# GridVeri V4: retrospective incident-context corroboration','',f'Recorded trials: {len(rows)}. Test contexts: {sum(c["split"]=="test" for c in cases)}.','', 'This is a date/state-context benchmark, not root-cause ground truth. EIA reports supply reported categories; NOAA narratives and EAGLE-I are separate evidence sources. Numerical target is observed state-day aggregate, NOT utility event impact.','', '| Model | Method | Test n | All-case accuracy | Coverage | Selective accuracy |','|---|---|---:|---:|---:|---:|']
 for r in m:
  if r['split']=='test':lines.append(f'| {r["model"]} | {r["method"]} | {r["n"]} | {r["accuracy_all"]:.3f} | {r["coverage"]:.3f} | '+(f'{r["selective_accuracy"]:.3f}' if r['selective_accuracy'] is not None else 'NA')+' |')
 lines+=['','No superiority claim is automatic. Report class imbalance, clustering, missing evidence and partial-year coverage. Semantic evidence support requires human adjudication; citation ID validity does not establish entailment. EIA-930 and FERC/NERC integration not performed.','See paired_comparisons.json; intervals withheld for fewer than six month blocks.']
 (OUT/'REPORT.md').write_text('\n'.join(lines)+'\n');(OUT/'MANUSCRIPT_EVIDENCE.md').write_text('\n'.join(lines)+'\n\nUse only verified trial outputs; final claims require review.\n')
 # publication-oriented vector figure; no fabricated values
 testm=[r for r in m if r['split']=='test']; svg=['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="'+str(90+28*len(testm))+'" viewBox="0 0 900 '+str(90+28*len(testm))+'">','<rect width="100%" height="100%" fill="white"/>','<text x="20" y="26" font-family="sans-serif" font-size="18">Reported category agreement (all cases)</text>']
 for i,r in enumerate(testm):
  y=48+i*28; name=html.escape(r['model']+' / '+r['method']);svg+=[f'<text x="20" y="{y+14}" font-family="sans-serif" font-size="12">{name}</text>',f'<rect x="330" y="{y}" width="{r["accuracy_all"]*450:.2f}" height="17" fill="#417699"/>',f'<text x="790" y="{y+14}" font-family="sans-serif" font-size="12">{100*r["accuracy_all"]:.1f}%</text>']
 svg.append('</svg>');(OUT/'test_accuracy.svg').write_text('\n'.join(svg))

def main():
 OUT.mkdir(exist_ok=True); a=argparse.ArgumentParser();a.add_argument('--models',nargs='+',default=['qwen3:0.6b','qwen3:1.7b']);args=a.parse_args(); status={'status':'started'};dump(OUT/'RUN_STATUS.json',status)
 try:
  cases=prepare(OUT); tags={m['name']:m['digest'] for m in api('/api/tags')['models']}; conf={'version':'4.0.1','cohort_sha256':digest(OUT/'cohort.json'),'sources_sha256':digest(OUT/'sources.json'),'model_digests':{m:tags[m] for m in args.models},'ollama':api('/api/version'),'methods':METHODS,'code':{p.name:digest(p) for p in sorted(pathlib.Path(__file__).parent.glob('*.py'))}}
  cp=OUT/'run_config.json'
  if cp.exists() and json.loads(cp.read_text())!=conf:raise RuntimeError('Run configuration changed. Preserve existing results and use new version.')
  dump(cp,conf); path=OUT/'trials.jsonl';done=journal(path); planned=[('deterministic',m) for m in ('keyword','fixed_guarded')]+[(model,m) for model in args.models for m in METHODS];total=len(cases)*len(planned)
  with path.open('a',buffering=1) as f:
   for split in ('development','calibration','test'):
    for model,method in planned:
     for c in cases:
      if c['split']!=split:continue
      key=(model,method,c['id']);
      if key in done:continue
      refpeak=max((x['peak'] for x in c['evidence']['outage'] if x['peak'] is not None),default=None);ref={'gold':c['gold'],'peak':refpeak};base={'id':c['id'],'date':c['date'],'split':split,'model':model,'method':method,'gold':c['gold'],'numeric_available':refpeak is not None}
      t=time.perf_counter()
      try:
       # no_guard must run same acquisition strategy, then omit validation.
       ans=infer(c,model,method);r={**base,**ans,**score(ans,ref),'status':'ok'}
      except Exception as exc:r={**base,'status':'error','error':repr(exc),'correct':False,'answered':False,'seconds':time.perf_counter()-t}
      f.write(json.dumps(r,allow_nan=False)+'\n');f.flush();done[key]=r;print(f'{len(done)}/{total} {split} {model} {method} {r["status"]}',flush=True)
    if split=='development':
     group=summarize([r for r in done.values() if r['split']=='development']);dump(OUT/'DEVELOPMENT_GATES.json',group)
     if any(r['errors']/r['n']>0.05 for r in group):raise RuntimeError('Development reliability gate failed; held-out evaluation not started')
  report(list(done.values()),cases);status={'status':'completed','planned':total,'recorded':len(done),'errors':sum(r['status']!='ok' for r in done.values()),'external_validation':'2024 later-year same reporting scheme; independent evidence sources, not independent root-cause adjudication','submission_ready':False}
 except BaseException as exc:
  status={'status':'stopped','error':repr(exc),'traceback':traceback.format_exc()};print(status['traceback'],flush=True)
  raise
 finally:
  dump(OUT/'RUN_STATUS.json',status);export()
if __name__=='__main__':main()
