import csv,json,hashlib,collections,statistics,math,sys,pathlib,zipfile,random
import argparse,tempfile
a=argparse.ArgumentParser(description='Verify original extension archive and author export; no inference.');a.add_argument('archive',type=pathlib.Path);a.add_argument('review',type=pathlib.Path);a.add_argument('--out',type=pathlib.Path,required=True);args=a.parse_args()
_tmp=tempfile.TemporaryDirectory();R=pathlib.Path(_tmp.name);O=args.out;A=O/'audit';A.mkdir(parents=True,exist_ok=True);S=O/'supplement'/'temporal';S.mkdir(parents=True,exist_ok=True)
with zipfile.ZipFile(args.archive) as z:
 for name in z.namelist():
  assert not pathlib.PurePosixPath(name).is_absolute() and '..' not in pathlib.PurePosixPath(name).parts
 z.extractall(R)
read=lambda p:json.loads(p.read_text()); sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
with zipfile.ZipFile(args.archive) as z:assert z.testzip() is None
for l in (R/'INPUT_SHA256SUMS').read_text().splitlines():
 h,p=l.split(maxsplit=1);assert sha(R/p.lstrip('* '))==h,p
lock=read(R/'run/inference.lock.json');assert lock['code_manifest']==sha(R/'INPUT_SHA256SUMS') and lock['prepared']==sha(R/'run/prepared.lock.json')
for k in ('cohort','sources'):assert read(R/'run/prepared.lock.json')[k]==sha(R/f'run/{k}.json')
cases=read(R/'run/cohort.json');co={c['id']:c for c in cases};pred=read(R/'run/predictions.json');assert len(co)==689 and len(pred)==6942 and len({(r['id'],r['method']) for r in pred})==6942
for r in pred:
 c=co[r['id']];assert all(c[k]==r[k] for k in ('date','split','gold'))
ck={};fail=collections.Counter();failed_attempts=badids=0
for p in (R/'run/checkpoints').glob('*.json'):
 c=co[p.stem];z=read(p);packet={'query':{k:c[k] for k in ('date','states','counties')},'context_records':[],'task_scope':'retrospective reported category prediction, not incident-specific attribution'}
 fingerprint=hashlib.sha256((json.dumps({'evidence':c['evidence'],'query':packet},sort_keys=True)+sha(R/'run/inference.lock.json')).encode()).hexdigest();assert fingerprint==z['fingerprint'];ck[p.stem]=z['result']
 for stage in ('direct','static','first','adaptive','critic'):
  a=z['result'][stage]
  if not a['valid']:
   fail[stage]+=1
   for t in a['attempts']:
    failed_attempts+=1
    try: badids+=bool(set(json.loads(t['raw'])['ids'])-set(a['record_ids']))
    except Exception:pass
assert set(ck)=={r['id'] for r in pred}
def metrics(rows):
 n=len(rows); by={l:[r for r in rows if r['gold']==l] for l in ('weather','non_weather')};rec={l:sum(r['label']==l for r in v)/len(v) if v else None for l,v in by.items()};cov=[r for r in rows if r['label'] in by];ps=[r for r in rows if r['p_weather'] is not None];return {'n':n,'weather_n':len(by['weather']),'non_weather_n':len(by['non_weather']),'balanced_accuracy':statistics.mean(rec.values()) if None not in rec.values() else None,'weather_recall':rec['weather'],'non_weather_recall':rec['non_weather'],'coverage':len(cov)/n if n else None,'weather_coverage':sum(r['label'] in by for r in by['weather'])/len(by['weather']) if by['weather'] else None,'non_weather_coverage':sum(r['label'] in by for r in by['non_weather'])/len(by['non_weather']) if by['non_weather'] else None,'selective_accuracy':sum(r['label']==r['gold'] for r in cov)/len(cov) if cov else None,'brier':statistics.mean((r['p_weather']-(r['gold']=='weather'))**2 for r in ps) if ps else None,'probability_n':len(ps)}
rows=list(csv.DictReader((R/'run/metrics.csv').open())); groups=collections.defaultdict(list)
for r in pred:groups[r['split'],r['method']].append(r)
for r in rows:
 for k,v in metrics(groups[r['split'],r['method']]).items():assert (v is None and r[k]=='') or (v is not None and math.isclose(v,float(r[k]),abs_tol=1e-12)),(r,k,v)
# Independently regenerate paired bootstrap with the recorded seed and grouping order.
wide=read(R/'run/wide_predictions.json');paired=read(R/'run/paired_comparisons.json')
for p in paired:
 rs=[r for r in wide if r['split']==p['split']];by=collections.defaultdict(list)
 for r in rs:by[r['date'][:7]].append(r)
 blocks=list(by.values());rng=random.Random(lock['seed'])
 def delta(rr):
  d=[]
  for l in ('weather','non_weather'):
   z=[r for r in rr if r['gold']==l]
   if not z:return None
   d.append(sum((r[p['method']]==l)-(r[p['comparator']]==l) for r in z)/len(z))
  return sum(d)/2
 vals=sorted(x for _ in range(2000) if (x:=delta([r for g in rng.choices(blocks,k=len(blocks)) for r in g])) is not None)
 assert math.isclose(delta(rs),p['delta'],abs_tol=1e-12)
 assert all(math.isclose(vals[int(q*(len(vals)-1))],v,abs_tol=1e-12) for q,v in zip((.025,.975),p['95pct_month_block_interval']))
review=read(pathlib.Path(args.review));j=review['judgments'];b=read(R/'run/human_review_blinded.json');key=read(R/'run/human_review_key_PRIVATE.json');assert review['dataset_sha256']==sha(R/'run/human_review_blinded.json') and set(j)=={r['review_id'] for r in b}=={r['review_id'] for r in key}
assert set(v['decision'] for v in j.values())<={'Confirm','Partly supported','Reject','Uncertain'}
counts=collections.Counter(v['decision'] for v in j.values());repeat=[r for r in key if r['repeat_of']];orig=[r for r in key if not r['repeat_of']];methods={m:dict(collections.Counter(j[r['review_id']]['decision'] for r in orig if r['method']==m)) for m in ('static_rag','critic_raw')};agreement=sum(j[r['review_id']]['decision']==j[r['repeat_of']]['decision'] for r in repeat)
empty=[r['review_id'] for r in b if r['prediction'] in ('weather','non_weather') and not r['cited_records'] and j[r['review_id']]['decision']=='Confirm']; cost=list(csv.DictReader((R/'run/model_cost.csv').open())); costs={}
for m in ('direct','static_rag','adaptive_rag','critic_raw'):
 allc=[r for r in cost if r['method']==m];test=[r for r in allc if r['split'].startswith('test')];costs[m]={'invalid_paths':sum(r['valid']=='False' for r in allc),'all_paths':len(allc),'test_invalid_paths':sum(r['valid']=='False' for r in test),'test_median_seconds':statistics.median(float(r['seconds']) for r in test),'test_mean_tokens':statistics.mean(int(r['prompt_tokens'])+int(r['output_tokens']) for r in test)}
result={'archive_sha256':sha(pathlib.Path(args.archive)),'review_sha256':sha(pathlib.Path(args.review)),'archive_integrity':'passed','verified_input_manifest':True,'verified_checkpoint_fingerprints':len(ck),'verified_metric_groups':len(rows),'verified_paired_intervals':len(paired),'case_counts':dict(collections.Counter(c['split'] for c in cases)),'evaluation_rows':len(pred),'review_all':dict(counts),'review_original_methods':methods,'repeat_matches':agreement,'repeat_n':len(repeat),'confirmed_definite_without_citations':len(empty),'failed_stages':dict(fail),'failed_stage_attempts':failed_attempts,'failed_stage_attempts_with_out_of_pool_ids':badids,'affected_contexts':sum(any(not a[s]['valid'] for s in ('direct','static','first','adaptive','critic')) for a in ck.values()),'method_cost':costs}
(A/'temporal_audit.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
# Copy aggregate files only, with reduced label/probability ledger; no raw evidence or private reviewer key.
import shutil
for f in ('metrics.csv','paired_comparisons.json','cohort_gate.json','frozen_policy.json','inference.lock.json','sources.json','risk_coverage.csv','reliability_bins.csv','natural_subgroups.csv','geographic_transfer_metrics.json','RUN_STATUS.json'):
 shutil.copy2(R/'run'/f,S/f)
for y in (2019,2020,2021,2022,2024,2025):shutil.copy2(R/f'run/sources_{y}.json',S/f'sources_{y}.json')
with (S/'reduced_prediction_ledger.csv').open('w') as f:
 fields=['id','split','date','gold','method','label','p_weather'];w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(pred)
# Aggregate author review (no private identifiers or source excerpts).
(S/'author_review_summary.json').write_text(json.dumps({k:result[k] for k in ('review_all','review_original_methods','repeat_matches','repeat_n','confirmed_definite_without_citations')},indent=2))
(S/'failure_and_cost_summary.json').write_text(json.dumps({k:result[k] for k in ('failed_stages','failed_stage_attempts','failed_stage_attempts_with_out_of_pool_ids','affected_contexts','method_cost')},indent=2))
