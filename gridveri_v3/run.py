import argparse, csv, hashlib, json, os, platform, statistics as st, sys, time, traceback, zipfile, shutil, html
from pathlib import Path
from collections import Counter
import numpy as np, sklearn, scipy
from gridveri.data import acquire,digest
from gridveri.run import get_api,write_json
from gridveri_v2.run import Journal,paired,table
from gridveri_v2.engine import assess,fit_calibration,probability,correct
from .engine import Learned,trial,check_cohort,COST
ROOT=Path(__file__).resolve().parents[1]
COHORT_SHA='4d1696f33e9f4f3ede9557f32f8d8c14651e2831ea24ee03363d7ccd797f7a4b'
SOURCE_SHA='a263e540a33880a387472aab7f2d63736d6616922e02583d873af7ed4e715525'
MODELS=['qwen3:0.6b','qwen3:1.7b']
def expected_plan(models):
    result=[]
    for mode in ('primary','archive_weather'):
        result.extend((mode,'deterministic',p) for p in ['persistence','analog','gb','trees','full_stack','fixed_acquire','utility']+(['weather'] if mode=='archive_weather' else []))
        for m in models:
            result.extend((mode,m,p) for p in ['agent','unguided']+(['direct_llm','rag_llm'] if mode=='primary' else []))
    return result

def group(rows):
    result={}
    for r in rows:result.setdefault((r['split'],r['mode'],r['model'],r['method']),[]).append(r)
    return result

def run_set(journal,events,learned,mode,model,policy):
    rows=[]
    for i,e in enumerate(events,1):
        r=journal.get(e,model,mode+'_'+policy)
        if r is None:r=trial(e,learned,policy,model,mode);journal.save(r)
        rows.append(r)
        if i%20==0 or i==1 or i==len(events) or r['status']!='ok':print(f"{e['split']} {mode} {model}/{policy} {i}/{len(events)} {r['status']} {r['seconds']:.2f}s {r.get('error','')}",flush=True)
    return rows

def key(mode,m,p):return '/'.join((mode,m,p))

def extra(rr):
    n=len(rr);valid=[r for r in rr if r['status']=='ok'];called=[r for r in rr if r.get('model_calls',0)>0];paths={tuple(r['actions']) for r in called if r['status']=='ok'}
    return {'llm_call_fraction':len(called)/n,'mean_extra_tools':sum(r.get('details',{}).get('extra_tools',0) for r in rr)/n,'distinct_called_paths':len(paths),'execution_rate':len(valid)/n}

def report(out,rows,cal,status,train_counties=None):
    groups=group(rows);metrics=[];comparisons=[];subgroups=[];risks=[];paths=[]
    with (out/'trials.jsonl').open('w') as f:
        for r in rows:f.write(json.dumps(r,allow_nan=False)+'\n')
    for (s,mode,m,p),rr in groups.items():
        c=cal.get(key(mode,m,p)) if s=='test' else None
        metrics.append({'split':s,'mode':mode,'model':m,'method':p,**assess(rr,c),**extra(rr)})
        if s!='test':continue
        for a,n in Counter(tuple(r['actions']) for r in rr).items():paths.append({'mode':mode,'model':m,'method':p,'path':' > '.join(a),'n':n})
        strata={'warning_present':[r for r in rr if r['warning_present']],'warning_absent':[r for r in rr if not r['warning_present']],'availability_lt80':[r for r in rr if r['availability']<80],'availability_ge80':[r for r in rr if r['availability']>=80]}
        if train_counties is not None:strata.update(seen_county=[r for r in rr if r['fips'] in train_counties],unseen_county=[r for r in rr if r['fips'] not in train_counties])
        if status.get('severe_peak_threshold') is not None:strata['severe_peak']=[r for r in rr if r['label'][0]>=status['severe_peak_threshold']]
        for k,sub in strata.items():
            if sub:subgroups.append({'mode':mode,'model':m,'method':p,'subgroup':k,**assess(sub,c)})
        if c:
            for t in np.linspace(0,1,21):
                a=[r for r in rr if probability(r,c) is not None and probability(r,c)>=t];risks.append({'mode':mode,'model':m,'method':p,'threshold':float(t),'coverage':len(a)/len(rr),'risk':1-st.mean(correct(r) for r in a) if a else None})
        if p=='agent':
            for (bs,bmode,bm,bp),br in groups.items():
                if bs!=s or bmode!=mode or not (bm=='deterministic' or bm==m and bp!='agent'):continue
                comp=paired(rr,br)
                if comp:comparisons.append({'mode':mode,'model':m,'baseline':bm+'/'+bp,**comp})
    for name,data in [('metrics',metrics),('paired_bootstrap',comparisons),('subgroups',subgroups),('risk_coverage',risks),('action_paths',paths)]:table(out/(name+'.csv'),data)
    write_json(out/'calibration.json',cal);status['recorded']=len(rows);status['errors']=sum(r['status']!='ok' for r in rows);status['test_trials']=sum(r['split']=='test' for r in rows)
    test=[r for r in metrics if r['split']=='test'];primary=[r for r in test if r['mode']=='primary'];status['primary_comparison']={}
    for r in primary:
        if r['method']=='agent':
            cs=[x for x in comparisons if x['mode']=='primary' and x['model']==r['model'] and x['baseline']=='deterministic/utility'];status['primary_comparison'][r['model']]=cs[0] if cs else None
    status['submission_ready']=False;write_json(out/'RUN_STATUS.json',status)
    lines=['# GridVeri-Agent V3 evidence report','',f"State: {status['state']}. {len(rows)} recorded trials; {status['errors']} execution errors.",'','Retrospective partial-record estimation only. Primary excludes warning codes; secondary includes archived warning overlap with unverified availability. Rolling average and source completeness may themselves be retrospective. Same archive as V1/V2; external validation not performed.','', '| Split | Arm | Model | Method | N | Joint success | Peak MAE | Duration MAE | Coverage | Seconds |','|---|---|---|---|---:|---:|---:|---:|---:|---:|']
    fmt=lambda v:'NA' if v is None else f'{v:.4f}'
    for r in metrics:lines.append('| '+' | '.join([str(r[k]) for k in ('split','mode','model','method','n')]+[fmt(r[k]) for k in ('joint_success','peak_mae','duration_mae','coverage','mean_seconds')])+' |')
    lines+=['','## Primary comparison: LLM versus identical learned utility controller','',json.dumps(status['primary_comparison'],indent=2),'','All model/policy configurations are fixed before evaluation. Month-block bootstrap intervals are unadjusted descriptive estimates. Two LLM backbones are not independent families. Failed executions count as joint failures; MAE conditional on valid predictions. Zero coverage is retained.','', '## Outstanding','External raw EAGLE-I/EIA/DOE/FERC validation, domain expert review, prospective knowledge timing, broader LLM families and independent novelty review remain unmet. No causal, operational or superiority claim is automatic.']
    (out/'REPORT.md').write_text('\n'.join(lines)+'\n')
    if test:
        for mode in ('primary','archive_weather'):
            data=[r for r in test if r['mode']==mode];h=64+len(data)*25;svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="{h}"><rect width="1000" height="{h}" fill="white"/><text x="12" y="25" font-size="17" font-family="Arial">2018 holdout: {mode} joint success</text>']
            for i,r in enumerate(data):
                y=44+i*25;v=r['joint_success'];label=html.escape(r['model']+'/'+r['method']);svg.append(f'<text x="12" y="{y+14}" font-size="12" font-family="Arial">{label}</text><rect x="310" y="{y}" width="600" height="16" fill="#e8e8e8"/><rect x="310" y="{y}" width="{600*v}" height="16" fill="#355f82"/><text x="921" y="{y+13}" font-size="12">{v:.1%}</text>')
            (out/(mode+'_joint_success.svg')).write_text(''.join(svg)+'</svg>')
    (out/'MANUSCRIPT_EVIDENCE.md').write_text('# Manuscript evidence starter — not submission-ready\n\n'+(ROOT/'research_v3'/'PROTOCOL.md').read_text()+'\n\n## Results\n'+('\n'.join(lines) if test else 'No held-out results were generated. See REPORT.md.')+'\n')
    # TeX evidence draft generated only from actual rows; no invented citations or results.
    if status['state']=='complete_locked_holdout':
        esc=lambda v:str(v).replace('_',r'\_').replace('%',r'\%')
        tex=[r'\documentclass[11pt]{article}',r'\usepackage[margin=1in]{geometry}',r'\usepackage{booktabs}',r'\title{GridVeri-Agent: Value-of-Information-Guided Evidence Acquisition for Retrospective Outage Estimation}',r'\author{Author details to be confirmed}',r'\begin{document}\maketitle',r'\begin{abstract}This evidence draft evaluates learned tool selection with and without small language models using archived county-level power outage records. The task is retrospective estimation, not prospective grid operation. Results are reported without assuming superiority.\end{abstract}',r'\section{Methods}Training and utility learning use disjoint 2015 time blocks; 2016 is development, 2017 calibration, and 2018 the locked historical holdout. The primary arm excludes archived weather warnings. The comparison of interest is the LLM controller against its matched deterministic utility controller. Joint success requires both relative errors within 25\%.',r'\section{Results}Primary arm; all test methods are reported.',r'\begin{tabular}{llrrr}\toprule Model & Method & N & Joint success & Duration MAE \\ \midrule']
        for r in primary:tex.append(f"{esc(r['model'])} & {esc(r['method'])} & {r['n']} & {r['joint_success']:.4f} & {fmt(r['duration_mae'])} \\\\")
        tex.extend([r'\bottomrule\end{tabular}',r'\section{Discussion and limitations}A single retrospective archive and two small models from one family cannot establish general operational utility. Weather availability, external validation, domain review and novelty review remain outstanding. The accompanying evidence report contains the full comparisons and uncertainty estimates.',r'\section{Data availability}Source archive: Zenodo record 22651795, DOI 10.5281/zenodo.22651795. Code, protocol, run fingerprints and trial records are included in the evidence export.',r'\end{document}'])
        (out/'evidence_draft.tex').write_text('\n'.join(tex)+'\n')

def bundle(out):
    dest=ROOT/'UPLOAD_THIS_GRIDVERI_V3_RESULTS.zip';tmp=dest.with_suffix('.tmp')
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(out.rglob('*')):
            if p.is_file() and not p.name.startswith('journal.sqlite'):z.write(p,'results_v3/'+str(p.relative_to(out)))
        for folder in ('gridveri_v3','gridveri_v2','gridveri','research_v3','tests_v3'):
            for p in sorted((ROOT/folder).rglob('*')):
                if p.is_file() and '__pycache__' not in p.parts:z.write(p,str(p.relative_to(ROOT)))
        for p in (ROOT/'RUN_GRIDVERI_V3_MAC.sh',ROOT/'requirements_v2.txt',ROOT/'datasets'/'manifest.json'):
            if p.exists():z.write(p,str(p.relative_to(ROOT)))
    tmp.replace(dest);print('Evidence export:',dest,flush=True)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--models',nargs='+',default=MODELS);args=ap.parse_args();out=ROOT/'results_v3';out.mkdir(exist_ok=True)
    status={'state':'initializing','external_validation':'not performed','design':'locked retrospective primary and archive sensitivity','planned':len(expected_plan(args.models))*480};cal={};journal=None;train_counties=None;incompatible=False;rc=0
    try:
        cp=ROOT/'results_v2'/'cohort.json'
        if not cp.exists() or digest(cp)!=COHORT_SHA:raise RuntimeError('V2 cohort missing or differs from uploaded frozen cohort. Restore original results_v2/cohort.json; do not regenerate test selection.')
        source=acquire(ROOT)
        if digest(source)!=SOURCE_SHA:raise RuntimeError('Original archive SHA-256 differs')
        cohort=json.loads(cp.read_text());check_cohort(cohort);splits=cohort['splits'];train_counties={e['early']['fips'] for e in splits['train']};status['severe_peak_threshold']=float(np.quantile([e['label'][0] for e in splits['train']],.9));print('Frozen source and cohort verified',flush=True)
        tags={m['name']:m['digest'] for m in get_api('/api/tags')['models']};missing=[m for m in args.models if m not in tags]
        if missing:raise RuntimeError(f'Missing models {missing}')
        config={'protocol':'3.0.0','cohort_sha256':COHORT_SHA,'source_sha256':SOURCE_SHA,'models':{m:tags[m] for m in args.models},'runtime':get_api('/api/version'),'python':sys.version,'platform':platform.platform(),'numpy':np.__version__,'sklearn':sklearn.__version__,'scipy':scipy.__version__,'cost':COST,'plan':expected_plan(args.models),'code':{str(p.relative_to(ROOT)):digest(p) for d in ('gridveri_v3','gridveri_v2','gridveri') for p in sorted((ROOT/d).glob('*.py'))}}
        config=json.loads(json.dumps(config));cf=out/'run_config.json'
        if cf.exists() and json.loads(cf.read_text())!=config:incompatible=True;raise RuntimeError('V3 fingerprint differs: preserve original run, use a separately versioned directory')
        write_json(cf,config);shutil.copyfile(cp,out/'cohort.json');journal=Journal(out/'journal.sqlite')
        # Fit once per arm, development first; no tuning or performance-based exclusion.
        engines={};manifest={}
        for mode in ('primary','archive_weather'):
            print('Training '+mode,flush=True);engines[mode]=Learned(splits['train'],mode=='archive_weather');manifest[mode]=engines[mode].manifest;write_json(out/'TRAINING_AUDIT.json',manifest)
        plan=expected_plan(args.models);status['state']='development'
        for mode,m,p in plan:run_set(journal,splits['development'],engines[mode],mode,m,p)
        dev=group(journal.all());gates={}
        for mode,m,p in plan:
            rr=dev['development',mode,m,p];gates[key(mode,m,p)]={**assess(rr,None),**extra(rr)}
        write_json(out/'DEVELOPMENT_GATES.json',gates)
        # Engineering gate, not performance selection. All negative findings are retained.
        if any(x['execution_rate']<.95 for x in gates.values()):status['state']='stopped_execution_gate';return
        status['state']='calibration'
        for mode,m,p in plan:
            rr=run_set(journal,splits['calibration'],engines[mode],mode,m,p);cal[key(mode,m,p)]=fit_calibration(rr)
        write_json(out/'calibration.json',cal);status['state']='test'
        for mode,m,p in plan:run_set(journal,splits['test'],engines[mode],mode,m,p)
        status['state']='complete_locked_holdout'
    except (Exception,KeyboardInterrupt) as e:
        status.update(state='interrupted_or_error',error=repr(e));traceback.print_exc();rc=1
    finally:
        if not incompatible:
            rows=journal.all() if journal else []
            if journal:journal.close()
            if not cal and (out/'calibration.json').exists():cal=json.loads((out/'calibration.json').read_text())
            report(out,rows,cal,status,train_counties);bundle(out)
    if rc:sys.exit(rc)
if __name__=='__main__':main()
