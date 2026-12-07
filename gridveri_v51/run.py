"""Fixed benchmark evaluation, transactional resume, reports from observed trials only."""
import argparse,collections,csv,hashlib,html,json,os,pathlib,random,sqlite3,statistics,time,traceback,zipfile
from . import benchmark as b,engine as e
from .ollama import api, BUDGETS
from . import recovery
from .data import digest
ROOT=b.ROOT; OUT=ROOT/'results_v51';ZIP=ROOT/'UPLOAD_THIS_GRIDVERI_V51_RESULTS.zip'
BASE=('always_weather','always_nonweather','keyword','logistic')
METHODS=('direct','static','static_guarded','fixed','matched_rule','adaptive','no_grid','no_verification')

def dump(p,x):
 t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,indent=2,allow_nan=False));t.replace(p)
def csvout(p,rows,fields=None):
 if not rows and not fields:return
 with p.open('w',newline='',encoding='utf8') as f:
  w=csv.DictWriter(f,fieldnames=fields or list(rows[0]),extrasaction='ignore');w.writeheader();w.writerows(rows)
def export():
 tmp=ZIP.with_suffix('.tmp')
 with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
  for folder in (OUT,ROOT/'gridveri_v51',ROOT/'tests_v51',ROOT/'research_v5',ROOT/'research_v51'):
   for p in sorted(folder.rglob('*')):
    if p.is_file() and '__pycache__' not in p.parts:z.write(p,p.relative_to(ROOT))
  for p in (ROOT/'RUN_GRIDVERI_V51_MAC.sh',ROOT/'README_V51.md',ROOT/'requirements_v5.txt',ROOT/'logs/v51_launcher.log'):
   if p.exists():z.write(p,p.relative_to(ROOT))
 tmp.replace(ZIP);print('Evidence export:',ZIP,flush=True)
def score(a,c):
 ref=e.peak({x['id']:x for x in c['evidence']['outage']});p=a.get('peak')
 return {'correct':a['label']==c['gold'],'answered':a['label']!='uncertain','peak_reference':ref,'peak_abs_error':abs(p-ref) if p is not None and ref is not None else None,'peak_exact':p==ref if p is not None and ref is not None else False}
def metrics(rows):
 groups=collections.defaultdict(list)
 for r in rows:groups[(r['split'],r['model'],r['method'])].append(r)
 out=[]
 for (sp,m,me),g in sorted(groups.items()):
  n=len(g);ok=[r for r in g if r['status']=='ok'];ans=[r for r in ok if r['answered']];right=sum(r.get('correct',False) for r in g);rec=[]
  for label in ('weather','non_weather'):
   sub=[r for r in g if r['gold']==label];rec.append(sum(r.get('correct',False) for r in sub)/len(sub) if sub else None)
  errs=[r['peak_abs_error'] for r in ok if r.get('peak_abs_error') is not None];refn=sum(r.get('peak_reference') is not None for r in g)
  out.append(dict(split=sp,model=m,method=me,n=n,errors=n-len(ok),accuracy=right/n,balanced_accuracy=statistics.mean(rec) if all(x is not None for x in rec) else None,weather_recall=rec[0],nonweather_recall=rec[1],coverage=len(ans)/n,selective_accuracy=right/len(ans) if ans else None,quote_valid_answered=sum(r.get('quote_valid',False) for r in ans)/len(ans) if ans else None,peak_mae=statistics.mean(errs) if errs else None,peak_scored_n=len(errs),peak_reference_n=refn,peak_exact_all_reference=sum(r.get('peak_exact',False) for r in g)/refn if refn else None,mean_seconds=statistics.mean(r.get('seconds',0) for r in g),mean_llm_calls=statistics.mean(r.get('llm_calls',0) for r in g),mean_tokens=statistics.mean(r.get('tokens',0) for r in g),distinct_paths=len({tuple(r.get('tools',[])) for r in ok})))
 return out

def paired(rows):
 blocks=collections.defaultdict(list)
 for r in rows:blocks[r['date'][:7]].append(r)
 def delta(rs):
  arr=[[r['diff'] for r in rs if r['gold']==lab] for lab in ('weather','non_weather')]
  return statistics.mean(statistics.mean(a) for a in arr) if all(arr) else None
 point=delta(rows);keys=sorted(blocks);vals=[]
 if len(keys)>=8 and point is not None:
  rng=random.Random(510)
  for _ in range(3000):
   v=delta([r for k in rng.choices(keys,k=len(keys)) for r in blocks[k]])
   if v is not None:vals.append(v)
 vals.sort();ci=[vals[int(.025*(len(vals)-1))],vals[int(.975*(len(vals)-1))]] if len(vals)>=2000 else None
 return {'n':len(rows),'month_blocks':len(keys),'balanced_accuracy_delta':point,'ci95':ci,'valid_resamples':len(vals)}

def readrows(db):return [json.loads(r[0]) for r in db.execute('SELECT payload FROM trials ORDER BY split,model,method,id')]
def review_files(cases,rows):
 by={c['id']:c for c in cases};records=[];key=[]
 for r in rows:
  if r['split']!='test' or r['method'] not in ('adaptive','matched_rule','static_guarded') or r['status']!='ok':continue
  c=by[r['id']];uid=hashlib.sha256(f"{r['id']}|{r['model']}|{r['method']}|blind".encode()).hexdigest()[:18];ev=[x for arr in c['evidence'].values() for x in arr if x['id'] in r['evidence_ids']]
  records.append(dict(review_id=uid,context_id=c['id'],date=c['date'],states=';'.join(c['states']),label=r['label'],reason=r['reason'],citations=json.dumps(r['citations']),retrieved_records=json.dumps(ev),reviewer_1_support='',reviewer_2_support='',reviewer_1_contradiction='',reviewer_2_contradiction='',adjudicated_support='',notes=''))
  key.append(dict(review_id=uid,model=r['model'],method=r['method'],gold=r['gold']))
 records.sort(key=lambda r:r['review_id']);csvout(OUT/'human_review_BLINDED.csv',records);csvout(OUT/'human_review_KEY_DO_NOT_GIVE_REVIEWERS.csv',key)
 refs=[dict(context_id=c['id'],date=c['date'],states=';'.join(c['states']),transcribed_category=c['reported_type'],mapped_label=c['gold'],source_row=c['source_row'],original_report_url=c['source'],primary_source_verified='',reviewer='',independent_investigation_url='',independent_category='',adjudication='') for c in cases if c['split']=='test'];csvout(OUT/'primary_source_and_FERC_NERC_review.csv',refs)

def report(rows,cases,complete):
 if not rows:return
 m=metrics(rows);csvout(OUT/'metrics.csv',m);test=[r for r in rows if r['split']=='test'];idx={(r['model'],r['method'],r['id']):r for r in test};comps=[]
 for model in sorted({r['model'] for r in test if r['model']!='deterministic'}):
  for bm,method in [(model,'matched_rule'),(model,'fixed'),(model,'static_guarded'),('deterministic','logistic'),('deterministic','keyword')]:
   ps=[]
   for c in cases:
    a=idx.get((model,'adaptive',c['id']));q=idx.get((bm,method,c['id']))
    if a and q:ps.append({'date':c['date'],'gold':c['gold'],'diff':int(a.get('correct',False))-int(q.get('correct',False))})
   if ps:comps.append({'model':model,'baseline_model':bm,'baseline':method,**paired(ps)})
 dump(OUT/'paired_comparisons.json',comps)
 # No hidden accuracy targets: negative findings are exported.
 # Class-conditioned results on positive-impact and no-positive-report contexts.
 impact={c['id']:c['impact'] for c in cases};sub=[]
 for typ in ('positive','zero_or_unreported'):
  for r in metrics([r for r in test if impact[r['id']]==typ]):sub.append({'impact':typ,**r})
 csvout(OUT/'impact_subgroups.csv',sub)
 if test:review_files(cases,rows)
 lines=['# GridVeri V5.1: benchmark-first retrospective incident classification','',f'Run complete: {complete}. Recorded trials: {len(rows)}.','Development is a recovery pilot: 913 original successful trials reused, 47 original failed trials retained in original_v5 and rerun. Original failures are not erased. Development timing and token usage are not directly comparable to fresh calibration/test because original failed-attempt costs are incomplete. All new calls use 240/768/1024 bounded JSON retries; held-out data remain untouched before this amendment.','', 'Primary estimand: balanced accuracy for agreement with mapped reported categories in a deliberately class-balanced sample of DOE-417 disturbance contexts. Includes disturbances with zero or unreported impact; not a representative outage prevalence estimate. The reference is a secondary transcription of archived DOE reports; direct primary-source review is outstanding. No causal diagnosis or real-time claim.','', '| Model | Method | Test n | Balanced accuracy | Coverage | Quote validity among answers | Mean seconds |','|---|---|---:|---:|---:|---:|---:|']
 def fmt(v):return 'NA' if v is None else f'{v:.3f}'
 for r in m:
  if r['split']=='test':lines.append(f"| {r['model']} | {r['method']} | {r['n']} | {fmt(r['balanced_accuracy'])} | {fmt(r['coverage'])} | {fmt(r['quote_valid_answered'])} | {fmt(r['mean_seconds'])} |")
 lines+=['','Primary contrast: adaptive vs matched-rule LLM, holding final model and evidence budget fixed. Month-block percentile bootstrap is descriptive; multiple secondary contrasts not adjusted. Calibration partition is descriptive; no calibrated probability claim. Exact quote matching does not establish semantic entailment. EAGLE-I state-day peak and EIA-930 national reporting aggregates are contextual, not incident-specific. Independent adjudication and novelty review are required.','', 'Do not claim superiority unless the actual primary contrast supports it; compare cost, coverage and class recalls.']
 (OUT/'REPORT.md').write_text('\n'.join(lines)+'\n');(OUT/'MANUSCRIPT_EVIDENCE.md').write_text('\n'.join(lines)+'\n\nSee PROTOCOL.md, source manifest, raw trial records and review worksheets. Not submission-ready.\n')
 testm=[r for r in m if r['split']=='test' and r['balanced_accuracy'] is not None];h=70+len(testm)*26
 svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="950" height="{h}" viewBox="0 0 950 {h}">','<rect width="100%" height="100%" fill="white"/>','<text x="20" y="28" font-family="sans-serif" font-size="18">Test balanced accuracy (abstentions incorrect)</text>']
 for i,r in enumerate(testm):
  y=45+i*26;svg.append(f'<text x="20" y="{y+13}" font-family="sans-serif" font-size="13">{html.escape(r["model"]+" / "+r["method"])}</text><rect x="350" y="{y}" width="{500*r["balanced_accuracy"]:.2f}" height="17" fill="#417699"/><text x="865" y="{y+13}" font-family="sans-serif" font-size="13">{100*r["balanced_accuracy"]:.1f}%</text>')
 svg.append('</svg>');(OUT/'test_balanced_accuracy.svg').write_text('\n'.join(svg))

def main():
 p=argparse.ArgumentParser();p.add_argument('--models',nargs='+',default=['qwen3:0.6b','qwen3:1.7b']);p.add_argument('--prepare-only',action='store_true');args=p.parse_args();OUT.mkdir(exist_ok=True);status={'status':'started'};dump(OUT/'RUN_STATUS.json',status);db=None;cases=[]
 try:
  original,prior_conf=recovery.snapshot(ROOT,OUT)
  cases,manifest=b.prepare(OUT)
  old_errors={(r['model'],r['method'],r['id']):r for r in original if r['status']=='error'}
  if args.prepare_only:status={'status':'benchmark_ready_no_inference','contexts':len(cases)};return
  tags={m['name']:m['digest'] for m in api('/api/tags')['models']};conf={'version':'5.1','retry_budgets':list(BUDGETS),'original_trials_sha256':recovery.EXPECTED['trials.jsonl'],'migration':'913 prior successes; 47 failed development keys rerun; untouched calibration/test','cohort_sha256':digest(OUT/'cohort.json'),'sources_sha256':digest(OUT/'sources.json'),'models':{m:tags[m] for m in args.models},'ollama':api('/api/version'),'code':{p.name:digest(p) for p in sorted(pathlib.Path(__file__).parent.glob('*.py'))},'methods':list(BASE)+list(METHODS)};cp=OUT/'run_config.json'
  if conf['models']!=prior_conf['models'] or conf['ollama']!=prior_conf['ollama']:raise RuntimeError('Model digest or Ollama version changed; do not combine runs.')
  if cp.exists() and json.loads(cp.read_text())!=conf:raise RuntimeError('Run configuration changed: do not mix results; preserve results_v5.')
  dump(cp,conf)
  from sklearn.linear_model import LogisticRegression
  from sklearn.pipeline import make_pipeline
  from sklearn.preprocessing import StandardScaler
  train=[c for c in cases if c['split']=='development'];clf=make_pipeline(StandardScaler(),LogisticRegression(random_state=42,max_iter=2000));clf.fit([e.features(e.public(c)) for c in train],[c['gold'] for c in train])
  db=sqlite3.connect(OUT/'trials.sqlite');db.execute('CREATE TABLE IF NOT EXISTS trials(split TEXT,model TEXT,method TEXT,id TEXT,payload TEXT,PRIMARY KEY(model,method,id))');db.commit()
  recovery.seed(db,original)
  print('V5.1 recovery: preserved 913 original successes; 47 original failed development keys eligible for repair.',flush=True)
  done={(r[0],r[1],r[2]) for r in db.execute('SELECT model,method,id FROM trials')};planned=[('deterministic',m) for m in BASE]+[(model,m) for model in args.models for m in METHODS];total=len(cases)*len(planned)
  for sp in ('development','calibration','test'):
   for model,method in planned:
    streak=0
    for c in cases:
     if c['split']!=sp or (model,method,c['id']) in done:continue
     start=time.perf_counter();base=dict(id=c['id'],date=c['date'],split=sp,model=model,method=method,gold=c['gold'],peak_reference=e.peak({x['id']:x for x in c['evidence']['outage']}))
     try:a=e.infer(e.public(c),model,method,clf=clf);r={**base,**a,**score(a,c),'status':'ok'};streak=0
     except Exception as exc:r={**base,'status':'error','error':repr(exc),'correct':False,'answered':False,'seconds':time.perf_counter()-start,'llm_attempts':getattr(exc,'attempts',[])};r['llm_calls']=len(r['llm_attempts']);r['tokens']=sum(t.get('prompt_tokens',0)+t.get('output_tokens',0) for t in r['llm_attempts']);streak+=1
     old=old_errors.get((model,method,c['id']));r['origin']='v5.1_repair_of_failed_development' if old else 'v5.1_new_trial'
     if old:r['original_error']=old['error'];r['original_seconds']=old['seconds']
     db.execute('INSERT INTO trials VALUES (?,?,?,?,?)',(sp,model,method,c['id'],json.dumps(r,allow_nan=False)));db.commit();done.add((model,method,c['id']));print(f'{len(done)}/{total} {sp} {model}/{method} {r["status"]}',flush=True)
     if streak>=5:raise RuntimeError('Five consecutive trial failures: diagnostics exported; do not silently change protocol.')
   if sp=='development':
    mm=metrics([r for r in readrows(db) if r['split']==sp]);dump(OUT/'DEVELOPMENT_GATES.json',mm)
    if any(r['errors']/r['n']>.05 for r in mm):raise RuntimeError('Development reliability failure; held-out inference not started.')
  rr=readrows(db);status={'status':'completed','planned':total,'recorded':len(rr),'errors':sum(r['status']!='ok' for r in rr),'submission_ready':False,'manual_review_required':True,'original_development_errors':47,'reused_original_successes':913}
 except BaseException as ex:
  status={'status':'stopped','error':repr(ex),'traceback':traceback.format_exc()};print(status['traceback'],flush=True);raise
 finally:
  if db is not None:
   rr=readrows(db);status.update(recorded=len(rr),errors=sum(r['status']!='ok' for r in rr),original_development_errors=47,reused_original_successes=913);db.close();(OUT/'trials.jsonl').write_text(''.join(json.dumps(r,allow_nan=False)+'\n' for r in rr))
   try:report(rr,cases,status['status']=='completed')
   except Exception as ex:status['report_error']=repr(ex)
  dump(OUT/'RUN_STATUS.json',status);export()
if __name__=='__main__':main()
