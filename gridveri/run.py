import argparse, csv, hashlib, json, math, os, platform, random, statistics as st, time, traceback, urllib.request, zipfile
from pathlib import Path
from .data import acquire, build, digest
from .agent import Ollama, run_agent, deterministic, POLICIES
from .core import success, conformal_radius, choose_threshold, calibrate_confidence
ROOT=Path(__file__).resolve().parents[1]
def write_json(p,v):
    tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(v,indent=2,allow_nan=False)); tmp.replace(p)
def get_api(path):
    with urllib.request.urlopen('http://127.0.0.1:11434'+path,timeout=15) as r: return json.load(r)
def trial(e,dev,model,policy):
    llm=Ollama(model) if model!='deterministic' else None; t=time.monotonic(); result={'id':e['id'],'block':e['block'],'split':e['split'],'state':e['early']['state'],'availability':st.mean(e['early']['availability']),'model':model,'policy':policy,'label':e['label'],'early_truth':{'peak':e['early']['peak'],'mean':e['early']['mean']}}
    try:
        if llm: p,actions,verified=run_agent(e['early'],dev,llm,policy)
        else: p=deterministic(e['early'],dev,policy); actions=[]; verified=True
        result.update(status='ok',prediction=p,actions=actions,verified=verified)
    except Exception as ex: result.update(status='error',prediction=None,error=repr(ex),actions=[],verified=False)
    trace=llm.trace if llm else []; result.update(seconds=time.monotonic()-t,trace=trace,model_calls=len(trace),tokens=sum(x.get('prompt_tokens',0)+x.get('output_tokens',0) for x in trace)); return result

def avg(v): return st.mean(v) if v else None
def metric(rows,cal):
    good=[r for r in rows if r['prediction']]; valid_cal=[r for r in cal if r['prediction']]; pairs=[(r['prediction']['confidence'],success(r['prediction'],r['label'])) for r in valid_cal]
    # Empirical calibration threshold on raw confidence, fitted only on 2021.
    eligible_cal=[(r['prediction']['confidence'],success(r['prediction'],r['label'])) for r in valid_cal if r['policy'] not in ('gridveri','no_weather','fixed_verify') or r['verified']]
    threshold=choose_threshold(eligible_cal); selected=[r for r in good if threshold is not None and r['prediction']['confidence']>=threshold and (r['policy'] not in ('gridveri','no_weather','fixed_verify') or r['verified'])]
    result={'n':len(rows),'valid':len(good),'failure_rate':1-len(good)/len(rows),'joint_success_all':sum(success(r['prediction'],r['label']) for r in rows)/len(rows),'joint_success_valid':avg([success(r['prediction'],r['label']) for r in good]),'mean_seconds':avg([r['seconds'] for r in rows]),'mean_calls':avg([r['model_calls'] for r in rows]),'mean_tokens':avg([r['tokens'] for r in rows]),'mean_tools':avg([len(r['actions']) for r in rows]),'coverage':len(selected)/len(rows),'selective_risk':avg([not success(r['prediction'],r['label']) for r in selected]),'threshold':threshold,'calibration_n_valid':len(valid_cal),'raw_brier':avg([(r['prediction']['confidence']-success(r['prediction'],r['label']))**2 for r in good]),'calibrated_brier':avg([(calibrate_confidence(r['prediction']['confidence'],pairs)-success(r['prediction'],r['label']))**2 for r in good]) if pairs else None,'early_arithmetic_accuracy_all':sum(bool(r['prediction'] and all(math.isclose(r['prediction']['early_'+k],r['early_truth'][k],rel_tol=.005) for k in ('peak','mean'))) for r in rows)/len(rows)}
    for k in ('peak','duration'):
        errors=[abs(r['prediction'][k]-r['label'][k]) for r in good]; result[k+'_mae']=avg(errors); result[k+'_mape']=avg([abs(r['prediction'][k]-r['label'][k])/r['label'][k] for r in good]); rad=conformal_radius([abs(math.log(r['prediction'][k]/r['label'][k])) for r in valid_cal]); result[k+'_log_interval_radius']=rad; result[k+'_interval_coverage']=avg([abs(math.log(r['prediction'][k]/r['label'][k]))<=rad for r in good]) if rad is not None else None
    return result

def paired_ci(a,b):
    aa={r['id']:r for r in a}; bb={r['id']:r for r in b}; blocks={}
    for key in aa.keys()&bb.keys():
        x,y=aa[key],bb[key]; blocks.setdefault(x['block'],[]).append(int(success(x['prediction'],x['label']))-int(success(y['prediction'],y['label'])))
    if len(blocks)<2: return None
    rng=random.Random(42); arr=list(blocks.values()); samples=[]
    for _ in range(2000):
        draw=[z for block in rng.choices(arr,k=len(arr)) for z in block]; samples.append(st.mean(draw))
    samples.sort(); return {'difference':st.mean([z for block in arr for z in block]),'ci95':[samples[49],samples[1949]],'month_blocks':len(arr),'note':'Descriptive month-block bootstrap; dependence across months can remain.'}

def report(out,records,cohort,expected):
    groups={}
    for r in records: groups.setdefault((r['model'],r['policy']),{'calibration':[],'test':[]})[r['split']].append(r)
    metrics=[]; strata=[]; comparisons=[]; risk_rows=[]
    for (m,p),g in groups.items():
        if not g['test']: continue
        metrics.append({'model':m,'policy':p,**metric(g['test'],g['calibration'])})
        for subset,rr in [('low_availability',[r for r in g['test'] if r['availability']<80]),('higher_availability',[r for r in g['test'] if r['availability']>=80])]:
            if rr: strata.append({'model':m,'policy':p,'subset':subset,**metric(rr,g['calibration'])})
        for state in sorted(set(r['state'] for r in g['test'])):
            rr=[r for r in g['test'] if r['state']==state]
            if len(rr)>=5: strata.append({'model':m,'policy':p,'subset':'state:'+state,**metric(rr,g['calibration'])})
        # Descriptive risk-coverage curve, not a test-tuned threshold.
        for t in [0,.1,.2,.3,.4,.5,.6,.7,.8,.9,1]:
            ss=[r for r in g['test'] if r['prediction'] and r['prediction']['confidence']>=t and (p not in ('gridveri','no_weather','fixed_verify') or r['verified'])]; risk_rows.append({'model':m,'policy':p,'threshold':t,'coverage':len(ss)/len(g['test']),'risk':avg([not success(r['prediction'],r['label']) for r in ss])})
        if p=='gridveri':
            for (other,op),gg in groups.items():
                if (other==m and op!=p) or other=='deterministic': comparisons.append({'model':m,'baseline':other+'/'+op,'paired_joint_success':paired_ci(g['test'],gg['test'])})
    def table(name,rows):
        if rows:
            with open(out/name,'w',newline='') as f: w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    table('metrics.csv',metrics); table('natural_subgroups.csv',strata); table('risk_coverage.csv',risk_rows); write_json(out/'paired_bootstrap.json',comparisons)
    counts={'expected':expected,'recorded':len(records),'errors':sum(r['status']!='ok' for r in records),'eligible':cohort['eligible_by_split'],'data_counts':cohort['counts']}; write_json(out/'RUN_STATUS.json',counts)
    lines=['# GridVeri-Agent run report','',f"Recorded {len(records)} / {expected} trials; {counts['errors']} failed trials.",'','**Scope:** retrospective partial-record estimation on weather-overlapping county events. Not causal diagnosis, live forecasting, or independent operational validation. Peak/duration labels are published processed archive quantities.','','| Model | Policy | N | Joint success (all) | Failure rate | Peak MAE | Duration MAE | Coverage |','|---|---|---:|---:|---:|---:|---:|---:|']
    def fmt(v): return 'NA' if v is None else f'{v:.3f}'
    for r in metrics: lines.append('| '+' | '.join(str(r[k]) if k in ('model','policy','n') else fmt(r[k]) for k in ('model','policy','n','joint_success_all','failure_rate','peak_mae','duration_mae','coverage'))+' |')
    lines+=['','Calibration is 2021 only; held-out testing is 2022. Intervals are exploratory under distribution shift. No acceptance or novelty claims follow automatically. Failed trials count as joint failures; error magnitudes are valid-response-only. No energy-not-served or exact customer-hours are inferred from smoothed maxima.','', 'Independent DOE/EIA/FERC validation, additional model families, expert review and prospective data remain separate tasks.']
    (out/'REPORT.md').write_text('\n'.join(lines)+'\n')
    # Dependency-free scientific draft chart, all actual recorded trial metrics.
    import html
    h=65+len(metrics)*29; svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="{h}" viewBox="0 0 900 {h}"><rect width="900" height="{h}" fill="white"/><text x="12" y="25" font-family="sans-serif" font-size="17">Held-out joint success (all attempted trials)</text>']
    for i,r in enumerate(metrics):
        y=44+i*29; x=310; v=r['joint_success_all']; label=html.escape(r['model']+' / '+r['policy']); svg.append(f'<text x="12" y="{y+14}" font-family="sans-serif" font-size="12">{label}</text><rect x="{x}" y="{y}" width="500" height="18" fill="#eeeeee"/><rect x="{x}" y="{y}" width="{500*v}" height="18" fill="#355f82"/><text x="820" y="{y+14}" font-family="sans-serif" font-size="12">{v:.1%}</text>')
    (out/'joint_success.svg').write_text(''.join(svg)+'</svg>')

def preflight_ok(rows,models,policies):
    return all(len([r for r in rows if r['model']==m and r['policy']==p])==3 and sum(r['status']=='ok' for r in rows if r['model']==m and r['policy']==p)>=2 for m in models for p in policies)

def development_preflight(out,dev,models):
    # No calibration/test targets are used to decide whether the software is runnable.
    path=out/'DEVELOPMENT_PREFLIGHT.json'
    if path.exists():
        cached=json.loads(path.read_text())
        if preflight_ok(cached,models,POLICIES):
            print('Reusing successful development-only preflight.',flush=True); return
    if len(dev)<4: raise RuntimeError('At least four development cases needed for preflight.')
    probes=sorted(dev,key=lambda e:e['id'])[:3]; ids={e['id'] for e in probes}; reference=[e for e in dev if e['id'] not in ids]
    rows=[]
    for m in models:
        for p in POLICIES:
            for e in probes:
                r=trial(e,reference,m,p); rows.append(r); write_json(path,rows)
                print(f"Preflight {len(rows)}/{len(models)*len(POLICIES)*3} {m} {p}: {r['status']} {r.get('error','')} ({r['seconds']:.1f}s)",flush=True)
            if not preflight_ok(rows,[m],[p]):
                raise RuntimeError(f'Development preflight failed for {m}/{p}; see {path}. No full experiment launched.')

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--models',nargs='+',required=True); ap.add_argument('--calibration',type=int,default=80); ap.add_argument('--test',type=int,default=240); ap.add_argument('--development',type=int,default=3000); ap.add_argument('--retry-errors',action='store_true'); a=ap.parse_args()
    if min(a.calibration,a.test)<1 or a.development<4: ap.error('positive cohort sizes and at least 4 development cases required')
    out=ROOT/'results'; out.mkdir(exist_ok=True); data=acquire(ROOT); cohort=build(ROOT,data,dev_n=a.development,cal_n=a.calibration,test_n=a.test); dev=cohort['splits']['development']; events=cohort['splits']['calibration']+cohort['splits']['test']; models=get_api('/api/tags')['models']; tags={m['name']:m['digest'] for m in models}; missing=[m for m in a.models if m not in tags]
    if missing: raise RuntimeError(f'Models not installed: {missing}')
    cfg={'cohort':cohort['config'],'models':{m:tags[m] for m in a.models},'runtime':get_api('/api/version'),'platform':platform.platform(),'python':platform.python_version(),'protocol':'1.0.2','cohort_sha256':digest(ROOT/'datasets'/'cohort.json'),'source_sha256':digest(data),'code_sha256':{p.name:digest(p) for p in (ROOT/'gridveri').glob('*.py')}}
    run_id=hashlib.sha256(json.dumps(cfg,sort_keys=True).encode()).hexdigest()[:12]; out=out/run_id; out.mkdir(exist_ok=True); write_json(out/'run_config.json',cfg); jobs=[('deterministic',p) for p in ('persistence','analog_numeric')]+[(m,p) for m in a.models for p in POLICIES]; expected=len(events)*len(jobs); journal=out/'trials.jsonl'; old={}
    if journal.exists():
        with open(journal) as f:
            for line in f:
                try:r=json.loads(line);old[(r['model'],r['policy'],r['id'])]=r
                except json.JSONDecodeError: continue
        # Rewrite to eliminate any incomplete last line after an interruption.
        tmp=journal.with_suffix('.tmp'); tmp.write_text(''.join(json.dumps(r,allow_nan=False)+'\n' for r in old.values())); tmp.replace(journal)
    try:
        for model in a.models:
            print(f'Checking local model: {model}',flush=True)
            probe=Ollama(model).ask('Return exactly the JSON object {\"ready\":true}. This is a runtime connectivity check, not a research trial.')
            if probe.get('ready') is not True: raise RuntimeError(f'Model failed JSON runtime preflight: {model}: {probe}')
        development_preflight(out,dev,a.models)
        consecutive_connection_errors=0
        consecutive_errors=0
        for model,policy in jobs:
            for e in events:
                key=(model,policy,e['id'])
                if key in old and not (a.retry_errors and old[key]['status']!='ok'): continue
                r=trial(e,dev,model,policy); old[key]=r
                with open(journal,'a') as f: f.write(json.dumps(r,allow_nan=False)+'\n'); f.flush(); os.fsync(f.fileno())
                print(f'{len(old)}/{expected} {model} {policy} {e["id"]} {r["status"]} ({r["seconds"]:.1f}s) {r.get("error","")}',flush=True)
                consecutive_errors=consecutive_errors+1 if r['status']=='error' else 0
                if consecutive_errors>=5: raise RuntimeError('Five consecutive trial errors. Inspect saved traces before continuing; no automatic prediction fallback.')
                if r['status']=='error' and any(x in r.get('error','') for x in ('URLError','TimeoutError','ConnectionResetError','HTTPError')): consecutive_connection_errors+=1
                else: consecutive_connection_errors=0
                if consecutive_connection_errors>=5: raise RuntimeError('Five consecutive transport/API failures. Fix runtime and rerun with --retry-errors.')
                if len(old)%100==0: report(out,list(old.values()),cohort,expected)
    finally:
        report(out,list(old.values()),cohort,expected)
        bundle=ROOT/'UPLOAD_THIS_GRIDVERI_V102_RESULTS.zip'
        with zipfile.ZipFile(bundle,'w',zipfile.ZIP_DEFLATED) as z:
            for f in out.iterdir():
                if f.is_file(): z.write(f,'results/'+f.name)
            z.write(ROOT/'datasets'/'coverage_audit.json','coverage_audit.json'); z.write(ROOT/'datasets'/'manifest.json','dataset_manifest.json'); z.write(ROOT/'research'/'PROTOCOL.md','PROTOCOL.md')
        print('Results bundle:',bundle,flush=True)
    if len(old)!=expected or any(r['status']!='ok' for r in old.values()): print('WARNING: incomplete or failed trials; inspect RUN_STATUS.json; no readiness claim.',flush=True)
if __name__=='__main__': main()
