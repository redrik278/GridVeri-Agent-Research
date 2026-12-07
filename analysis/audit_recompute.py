"""Read-only audit of frozen GridVeri archives. Usage: python audit_recompute.py /path/to/archives /output/directory."""
import ast,csv,json,zipfile,hashlib,collections,sys,pathlib,re,statistics
ROOT=pathlib.Path(sys.argv[1]); OUT=pathlib.Path(sys.argv[2]); OUT.mkdir(parents=True,exist_ok=True)
files={'V51':'UPLOAD_THIS_GRIDVERI_V51_RESULTS(2).zip','V6':'UPLOAD_THIS_GRIDVERI_V6_RESULTS.zip','V7':'UPLOAD_THIS_GRIDVERI_V7_RESULTS(1).zip'}
zs={v:zipfile.ZipFile(ROOT/f) for v,f in files.items()}; pref={'V51':'results_v51/','V6':'results_v6/','V7':'results_v7/'}
sha=lambda b:hashlib.sha256(b).hexdigest()
load=lambda v,n:json.loads(zs[v].read(pref[v]+n))
coh={v:load(v,'cohort.json') for v in zs}; golds={v:{x['id']:x for x in rows} for v,rows in coh.items()}
report={'scope':'Archived-cohort consistency and output recomputation, not independent physical-cause adjudication or fresh inference. Raw XLS files not included in exports.','campaigns':{}}
for v,z in zs.items():
 assert z.testzip() is None
 src=z.read('gridveri_v51/benchmark.py' if v=='V51' else 'gridveri_v6/legacy/benchmark.py') if v!='V7' else zs['V6'].read('gridveri_v6/legacy/benchmark.py')
 node=next(n for n in ast.parse(src.decode()).body if isinstance(n,ast.FunctionDef) and n.name=='category');ns={'re':re};exec(compile(ast.Module(body=[node],type_ignores=[]),'category','exec'),ns)
 mismatches=[x['id'] for x in coh[v] if ns['category'](x['reported_type'])!=x['gold']];assert not mismatches
 rows=[json.loads(l) for l in z.read(pref[v]+'trials.jsonl').splitlines()] if v=='V51' else load(v,'trials.json')
 assert len(rows)=={'V51':3840,'V6':896,'V7':800}[v]
 assert len({(r['id'],r.get('model',''),r['method']) for r in rows})==len(rows)
 assert all((r['date'],r['split'],r['gold'])==tuple(golds[v][r['id']][k] for k in ('date','split','gold')) for r in rows)
 groups=collections.defaultdict(list)
 for r in rows:groups[r['split'],r.get('model',''),r['method']].append(r)
 metrics=[]
 for (sp,meth_model,meth),rr in sorted(groups.items()):
  rec={l:sum(r['label']==l and r['gold']==l for r in rr)/sum(r['gold']==l for r in rr) for l in ('weather','non_weather')};answered=[r for r in rr if r['label'] in rec]; correct=sum(r['label']==r['gold'] for r in rr)
  metrics.append({'split':sp,'model':meth_model,'method':meth,'n':len(rr),'balanced_accuracy':statistics.mean(rec.values()),'weather_recall':rec['weather'],'nonweather_recall':rec['non_weather'],'coverage':len(answered)/len(rr),'selective_accuracy':correct/len(answered) if answered else None,'errors':sum(r['status']!='ok' for r in rr)})
 with (OUT/f'{v}_recomputed_metrics.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(metrics[0]));w.writeheader();w.writerows(metrics)
 report['campaigns'][v]={'cohort_size':len(coh[v]),'category_mapping_matches':len(coh[v]),'trial_rows':len(rows),'trial_identity_matches':len(rows),'unique_trial_keys':len(rows),'errors':sum(r['status']!='ok' for r in rows),'test_dates':len({x['date'] for x in coh[v] if x['split']=='test'}),'source_archive_sha256':sha((ROOT/files[v]).read_bytes())}
 if v=='V7':
  by={(r['id'],r['method']):r for r in rows if r['split']=='test'}
  report['V7_hybrid_identical_to_baseline']=all(by[i,'v7_hybrid']['label']==by[i,'v6_logistic']['label'] for i in {k[0] for k in by});report['NRC_source_hashes_verified']=sum(sha(z.read('datasets_v7/'+m['path']))==m['sha256'] for m in load(v,'nrc_manifest.json'))
  report['NRC_source_files']=len(load(v,'nrc_manifest.json'))
  assert report['NRC_source_files']==report['NRC_source_hashes_verified']==312
  rv=json.loads((ROOT/'V7_review_03410fbfce73.json').read_text());raw=z.read(pref[v]+'human_review_BLINDED.csv');assert sha(raw)==rv['dataset_sha256'];review=list(csv.DictReader(raw.decode().splitlines()));j=rv['judgments'];assert set(j)=={r['review_id'] for r in review};report['human_review_counts']=dict(collections.Counter(x['decision'] for x in j.values()));assert len(j)==128
  dup=collections.defaultdict(list)
  for r in review:dup[tuple((k,val) for k,val in r.items() if k not in ('review_id','reviewer_decision','notes'))].append(j[r['review_id']]['decision'])
  report['human_review_duplicate_audit']={'unique':len(dup),'repeated':sum(len(g)>1 for g in dup.values()),'disagree':sum(len(set(g))>1 for g in dup.values())}
  report['human_review_by_answer_type']={k:dict(collections.Counter(j[x['review_id']]['decision'] for x in review if (x['label']=='uncertain')==abst)) for k,abst in [('definite',False),('abstention',True)]}
# Check date separation, not full independence.
sets={v:{x['date'] for x in c if x['split']=='test'} for v,c in coh.items()}
report['test_date_intersections']={a+'_'+b:len(sets[a]&sets[b]) for a,b in [('V51','V6'),('V51','V7'),('V6','V7')]};assert not any(report['test_date_intersections'].values())
# Re-evaluate geography in the archived source review, using the V6 state-heading parser's rule.
z=zs['V6'];ds=z.read('gridveri_v6/legacy/data.py').decode();ns={}
for l in ds.splitlines():
 if l.startswith(('STATES=','ABBR=')):exec(l,ns)
states=sorted(set(ns['STATES']+['ALASKA','HAWAII']),key=len,reverse=True);rx=re.compile(r'\b('+'|'.join(map(re.escape,states))+r')\s*:')
review=json.loads((ROOT/'Pasted text(20261201-181306).txt').read_text())['sources']; issues=[]; kinds=collections.Counter(); excluded=set()
for id,r in review.items():
 c=golds['V51'][id];s=r.get('source_evidence') or {};geo=sorted(set(rx.findall(s.get('area','').upper())))
 if r['decision']!='Matches' or not geo or geo!=c['states']:
  excluded.add(id);issues.append({'id':id,'date':c['date'],'benchmark_states':c['states'],'reviewed_source_area':s.get('area'),'parsed_states':geo,'author_decision':r['decision']})
 else:kinds[s.get('kind','unknown')]+=1
report['V51_source_review']={'author_decisions':dict(collections.Counter(x['decision'] for x in review.values())),'geography_agreement_and_author_match':dict(kinds),'excluded_count':len(excluded),'issues':issues,'scope':'Recheck of saved review evidence, not new direct retrieval or an independent expert audit.'}
r=[json.loads(l) for l in zs['V51'].read(pref['V51']+'trials.jsonl').splitlines()];sub=collections.defaultdict(list)
for x in r:
 if x['split']=='test' and x['id'] not in excluded:sub[x['model'],x['method']].append(x)
report['V51_source_review_sensitivity']=[{'model':m,'method':k,'n':len(rr),'balanced_accuracy':statistics.mean(sum(x['gold']==l and x['label']==l for x in rr)/sum(x['gold']==l for x in rr) for l in ('weather','non_weather'))} for (m,k),rr in sub.items() if k in ('adaptive','matched_rule','logistic','keyword')]
(OUT/'recomputed_audit.json').write_text(json.dumps(report,indent=2)); print(json.dumps(report,indent=2))
