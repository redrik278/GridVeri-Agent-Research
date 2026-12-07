import argparse,csv,hashlib,json,os,platform,random,sqlite3,statistics as st,sys,time,traceback,zipfile
from pathlib import Path
from collections import Counter
import numpy as np, sklearn, scipy
from gridveri.data import acquire,digest
from gridveri.run import get_api,write_json
from .cohort import build
from .engine import Tools,DETERMINISTIC,POLICIES,initial,trial,gate,assess,correct,fit_calibration,probability
ROOT=Path(__file__).resolve().parents[1]

def table(p,rows):
    if not rows: return
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r))); w.writeheader();w.writerows(rows)

def paired(a,b):
    aa={r['id']:r for r in a}; bb={r['id']:r for r in b}; blocks={}
    if aa.keys()!=bb.keys(): return None
    for k in sorted(aa):
        x,y=aa[k],bb[k];blocks.setdefault(x['block'],[]).append(int(correct(x))-int(correct(y)))
    if len(blocks)<2: return None
    rng=random.Random(42); values=list(blocks.values()); draws=[]
    for _ in range(2000): draws.append(st.mean(v for block in rng.choices(values,k=len(values)) for v in block))
    draws.sort(); return {'difference':st.mean(v for block in values for v in block),'ci_low':draws[49],'ci_high':draws[1949],'month_blocks':len(blocks)}

class Journal:
    def __init__(self,path):
        self.con=sqlite3.connect(path); self.con.execute('CREATE TABLE IF NOT EXISTS trials (split TEXT, model TEXT, policy TEXT, event TEXT, record TEXT, PRIMARY KEY(split,model,policy,event))');self.con.commit()
    def get(self,e,m,p):
        row=self.con.execute('SELECT record FROM trials WHERE split=? AND model=? AND policy=? AND event=?',(e['split'],m,p,e['id'])).fetchone();return json.loads(row[0]) if row else None
    def save(self,r):
        self.con.execute('INSERT INTO trials VALUES(?,?,?,?,?)',(r['split'],r['model'],r['policy'],r['id'],json.dumps(r,allow_nan=False)));self.con.commit()
    def all(self):return [json.loads(r[0]) for r in self.con.execute('SELECT record FROM trials ORDER BY rowid')]
    def close(self): self.con.close()

def run_set(journal,events,tools,model,policy,threshold):
    rows=[]; recent=[]
    for i,e in enumerate(events,1):
        r=journal.get(e,model,policy)
        if r is None:
            r=trial(e,tools,policy,threshold,model);journal.save(r)
            if model!='deterministic' or i%40==0 or i==len(events): print(f"{e['split']} {model}/{policy} {i}/{len(events)} {r['status']} {r['seconds']:.2f}s {r.get('error','')}",flush=True)
        rows.append(r); recent.append(r['status'])
        if len(recent)>=5 and recent[-5:]==['error']*5: raise RuntimeError(f'Five consecutive errors in {model}/{policy}; inspect traces; unchanged protocol will not overwrite failures.')
    return rows

def group(rows,split):
    g={}
    for r in rows:
        if r['split']==split:g.setdefault((r['model'],r['policy']),[]).append(r)
    return g

def report(out,rows,calibrations,status):
    with (out/'trials.jsonl').open('w') as f:
        for r in rows:f.write(json.dumps(r,allow_nan=False)+'\n')
    metrics=[]; strata=[]; risks=[]; paths=[]; comparisons=[]
    for split in ('development','calibration','test'):
        for (m,p),rr in group(rows,split).items():
            c=calibrations.get(m+'/'+p) if split=='test' else None
            metrics.append({'split':split,'model':m,'policy':p,**assess(rr,c)})
            if split!='test':continue
            for path,n in Counter(tuple(r['actions']) for r in rr).items():paths.append({'model':m,'policy':p,'path':' > '.join(path) or 'no_acquisition','n':n})
            for kind,sub in [('availability_lt80',[r for r in rr if r['availability']<80]),('availability_ge80',[r for r in rr if r['availability']>=80]),('warning_present',[r for r in rr if r['warning_present']]),('warning_absent',[r for r in rr if not r['warning_present']])]+[(f'state:{s}',[r for r in rr if r['state']==s]) for s in sorted({r['state'] for r in rr})]:
                if len(sub)>=5:strata.append({'model':m,'policy':p,'subgroup':kind,**assess(sub,c)})
            if c:
                for threshold in np.linspace(0,1,21):
                    s=[r for r in rr if probability(r,c) is not None and probability(r,c)>=threshold];risks.append({'model':m,'policy':p,'threshold':float(threshold),'coverage':len(s)/len(rr),'risk':1-st.mean([correct(r) for r in s]) if s else None})
    g=group(rows,'test')
    for (m,p),rr in g.items():
        if p!='agent':continue
        for (bm,bp),br in g.items():
            if (bm==m and bp!='agent') or bm=='deterministic':
                c=paired(rr,br)
                if c:comparisons.append({'model':m,'baseline':bm+'/'+bp,**c})
    for name,rr in [('metrics',metrics),('subgroups',strata),('risk_coverage',risks),('action_paths',paths),('paired_bootstrap',comparisons)]:table(out/(name+'.csv'),rr)
    write_json(out/'calibration.json',calibrations); status['recorded']=len(rows);status['errors']=sum(r['status']!='ok' for r in rows);write_json(out/'RUN_STATUS.json',status)
    test=[m for m in metrics if m['split']=='test']; lines=['# GridVeri-Agent V2 evidence report','',f"Execution state: {status['state']}; {len(rows)} recorded trials, {status['errors']} execution errors.",'','Retrospective partial-record estimation. Same source as V1, separate historical holdout (2018); not independent external validation, root-cause inference, live forecasting, or grid control. Numeric quantities are archive-derived.','', '| Split | Model | Policy | N | Joint success | Peak MAE | Duration MAE | Selective coverage | Mean seconds |','|---|---|---|---:|---:|---:|---:|---:|---:|']
    def fmt(x):return 'NA' if x is None else f'{x:.4f}'
    for r in metrics: lines.append('| '+' | '.join(str(r[k]) if k in ('split','model','policy','n') else fmt(r[k]) for k in ('split','model','policy','n','joint_success','peak_mae','duration_mae','coverage','mean_seconds'))+' |')
    lines+=['','## Evidence checks','',f"Development gates: {json.dumps(status.get('gates',{}))}",'','Threshold selection and interval residuals use the second chronological half of 2017; probability fitting uses the first. Coverage target is empirical, not guaranteed; zero coverage is retained. Conditional subgroup and month-block inference are descriptive. No thresholds selected on 2018.','', 'Failed executions count as joint failures; MAE and calibration are conditional on valid predictions. Full archive labels may reflect retrospective processing; availability and weather warning overlap are not live knowledge guarantees.','', '## Outstanding before submission','Independent external cohort and raw EIA/DOE/FERC corroboration, domain review, prospective applicability, literature/novelty audit, stronger model families, and manuscript review. No journal acceptance or superiority is assumed.']
    (out/'REPORT.md').write_text('\n'.join(lines)+'\n')
    if test:
        import html
        h=60+len(test)*27; svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="{h}"><rect width="900" height="{h}" fill="white"/><text x="10" y="25" font-family="Arial" font-size="16">2018 held-out joint estimation success</text>']
        for i,r in enumerate(test):
            y=45+i*27;v=r['joint_success'];label=html.escape(r['model']+'/'+r['policy']);svg.append(f'<text x="10" y="{y+13}" font-size="12" font-family="Arial">{label}</text><rect x="280" y="{y}" width="550" height="16" fill="#ececec"/><rect x="280" y="{y}" width="{550*v}" height="16" fill="#355f82"/><text x="838" y="{y+13}" font-size="12">{v:.1%}</text>')
        (out/'joint_success.svg').write_text(''.join(svg)+'</svg>')
    # Draft text only, generated from actual status; never a fabricated paper.
    (out/'MANUSCRIPT_EVIDENCE.md').write_text('# Manuscript evidence starter — NOT submission-ready\n\n## Methods\n'+(ROOT/'research_v2'/'PROTOCOL.md').read_text()+'\n## Results\nSee REPORT.md, metrics.csv and raw trial journal. '+('Held-out trials are recorded; inspect gates and statistical comparisons before claiming improvement.' if test else 'No held-out results are available.')+'\n\n## Discussion\nIndependent external validation and domain review remain outstanding.\n')

def bundle(out):
    dest=ROOT/'UPLOAD_THIS_GRIDVERI_V2_RESULTS.zip'; tmp=dest.with_suffix('.tmp')
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(out.rglob('*')):
            if p.is_file() and p.name not in ('scan.sqlite','journal.sqlite','journal.sqlite-journal'):z.write(p,'results_v2/'+str(p.relative_to(out)))
        for folder in ('gridveri_v2','research_v2','tests_v2'):
            for p in sorted((ROOT/folder).rglob('*')):
                if p.is_file() and '__pycache__' not in p.parts:z.write(p,str(p.relative_to(ROOT)))
        for p in (ROOT/'RUN_GRIDVERI_V2_MAC.sh',ROOT/'requirements_v2.txt',ROOT/'datasets'/'manifest.json'):
            if p.exists(): z.write(p,str(p.relative_to(ROOT)))
    tmp.replace(dest);print('Evidence export:',dest,flush=True)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--models',nargs='+',required=True);a=ap.parse_args();out=ROOT/'results_v2';out.mkdir(exist_ok=True)
    status={'state':'initializing','gates':{},'external_validation':'not performed'};journal=Journal(out/'journal.sqlite');calibrations={}; exitcode=0; incompatible=False
    try:
        source=acquire(ROOT);tags={m['name']:m['digest'] for m in get_api('/api/tags')['models']}; runtime=get_api('/api/version');missing=[m for m in a.models if m not in tags]
        if missing:raise RuntimeError(f'Missing Ollama models: {missing}')
        caps={'train':3500,'development':80,'calibration':160,'test':240};code={str(p.relative_to(ROOT)):digest(p) for folder in ('gridveri_v2','gridveri') for p in sorted((ROOT/folder).glob('*.py'))}; config={'protocol':'2.0.0','caps':caps,'models':{m:tags[m] for m in a.models},'runtime':runtime,'platform':platform.platform(),'python':sys.version,'numpy':np.__version__,'sklearn':sklearn.__version__,'scipy':scipy.__version__,'source_sha256':digest(source),'code':code}
        cf=out/'run_config.json'; previous=json.loads(cf.read_text()) if cf.exists() else None
        if previous and previous!=config:
            incompatible=True; journal.close(); print('Run fingerprint differs. Preserve results_v2; use a new versioned directory before running changed code or models.',file=sys.stderr); raise SystemExit(2)
        write_json(cf,config);cohort=build(out,source,caps);splits=cohort['splits']; print('Fitting numerical tools on 2015 only',flush=True);tools=Tools(splits['train']); threshold=float(np.median([initial(e['early'],tools)[1] for e in splits['development']]));write_json(out/'routing.json',{'development_median':threshold});status['state']='development'
        for p in DETERMINISTIC:run_set(journal,splits['development'],tools,'deterministic',p,threshold)
        groups=group(journal.all(),'development');best=max(assess(rr,None)['joint_success'] for (m,p),rr in groups.items() if m=='deterministic'); passed=[]
        for m in a.models:
            rr=run_set(journal,splits['development'],tools,m,'agent',threshold);g=gate(rr,best);status['gates'][m]=g;write_json(out/'DEVELOPMENT_GATES.json',status['gates']);print('Development gate:',m,json.dumps(g),flush=True)
            if g['pass']:passed.append(m)
        if not passed:status['state']='stopped_development_gate';return
        methods=[('deterministic',p) for p in DETERMINISTIC]+[(m,p) for m in passed for p in POLICIES];status['evaluated_models']=passed;status['state']='calibration'
        for m,p in methods:
            rr=run_set(journal,splits['calibration'],tools,m,p,threshold);calibrations[m+'/'+p]=fit_calibration(rr)
        write_json(out/'calibration.json',calibrations);status['calibration_target_met']={m:calibrations[m+'/agent']['threshold'] is not None for m in passed};status['state']='test'
        # Point estimates are evaluated even if selective coverage target is unmet; abstention remains explicit.
        for m,p in methods:run_set(journal,splits['test'],tools,m,p,threshold)
        status['state']='complete_historical_holdout';status['expected_calibration_and_test']=len(methods)*(caps['calibration']+caps['test'])
    except (Exception,KeyboardInterrupt) as e:
        status.update(state='interrupted_or_error',error=repr(e));traceback.print_exc();exitcode=1
    finally:
        if incompatible: raise SystemExit(2)
        try:
            rows=journal.all(); journal.close()
            if not calibrations and (out/'calibration.json').exists():calibrations=json.loads((out/'calibration.json').read_text())
            report(out,rows,calibrations,status);bundle(out)
        except Exception:traceback.print_exc();raise
    if exitcode:sys.exit(exitcode)
if __name__=='__main__':main()
