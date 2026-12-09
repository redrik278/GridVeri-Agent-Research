"""Offline public metric and bootstrap verification; no LLM."""
import csv,json,hashlib,collections,statistics,math,random,pathlib

def req(ok,msg):
 if not ok:raise ValueError(msg)
def verify(root):
 root=pathlib.Path(root);manifest=root/'SHA256SUMS'; listed={}
 for line in manifest.read_text().splitlines():
  h,n=line.split('  ',1);p=pathlib.PurePosixPath(n);req(not p.is_absolute() and '..' not in p.parts and n not in listed,'invalid manifest');listed[n]=h
 actual={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and '__pycache__' not in p.parts};req(actual==set(listed)|{'SHA256SUMS'},'unexpected or missing files')
 for n,h in listed.items():req(hashlib.sha256((root/n).read_bytes()).hexdigest()==h,'checksum '+n)
 d=root/'results'; rows=list(csv.DictReader((d/'reduced_prediction_ledger.csv').read_text().splitlines()));req(len(rows)==6942 and len({(r['id'],r['method']) for r in rows})==6942,'ledger size/uniqueness'); groups=collections.defaultdict(list); wide={}
 for r in rows:
  groups[r['split'],r['method']].append(r); x=wide.setdefault(r['id'],{k:r[k] for k in ('split','month','gold')});req(all(x[k]==r[k] for k in ('split','month','gold')),'case mismatch');x[r['method']]=r['label']
 req(collections.Counter(x['split'] for x in wide.values())=={'calibration':53,'test_2024':270,'test_2025':211},'case counts'); classes=('weather','non_weather')
 def metrics(rr):
  n=len(rr);by={l:[r for r in rr if r['gold']==l] for l in classes};rec={l:sum(r['label']==l for r in v)/len(v) if v else None for l,v in by.items()};cov=[r for r in rr if r['label'] in by];ps=[r for r in rr if r['p_weather']!=''];return dict(n=n,weather_n=len(by['weather']),non_weather_n=len(by['non_weather']),balanced_accuracy=statistics.mean(rec.values()),weather_recall=rec['weather'],non_weather_recall=rec['non_weather'],coverage=len(cov)/n,weather_coverage=sum(r['label'] in by for r in by['weather'])/len(by['weather']),non_weather_coverage=sum(r['label'] in by for r in by['non_weather'])/len(by['non_weather']),selective_accuracy=sum(r['label']==r['gold'] for r in cov)/len(cov) if cov else None,brier=statistics.mean((float(r['p_weather'])-(r['gold']=='weather'))**2 for r in ps) if ps else None,probability_n=len(ps))
 ms=list(csv.DictReader((d/'metrics.csv').read_text().splitlines()));req(len(ms)==39 and {(r['split'],r['method']) for r in ms}==set(groups),'metric groups')
 for r in ms:
  for k,v in metrics(groups[r['split'],r['method']]).items():req((v is None and r[k]=='') or (v is not None and math.isclose(v,float(r[k]),abs_tol=1e-12)),f'metric {r["split"]}/{r["method"]}/{k}')
 paired=json.loads((d/'paired_comparisons.json').read_text());req(len(paired)==12,'paired count');seed=json.loads((d/'inference.lock.json').read_text())['seed']
 for p in paired:
  rs=[r for r in wide.values() if r['split']==p['split']];by=collections.defaultdict(list)
  for r in rs:by[r['month']].append(r)
  blocks=list(by.values());rng=random.Random(seed)
  def delta(rr):
   vals=[]
   for l in classes:
    z=[r for r in rr if r['gold']==l]
    if not z:return None
    vals.append(sum((r[p['method']]==l)-(r[p['comparator']]==l) for r in z)/len(z))
   return sum(vals)/2
  vals=sorted(x for _ in range(2000) if (x:=delta([r for g in rng.choices(blocks,k=len(blocks)) for r in g])) is not None)
  req(math.isclose(delta(rs),p['delta'],abs_tol=1e-12),'paired delta');req(all(math.isclose(vals[int(q*(len(vals)-1))],v,abs_tol=1e-12) for q,v in zip((.025,.975),p['95pct_month_block_interval'])),'paired interval')
 print('PASS: 6,942 rows; 39 metric groups; 12 bootstrap intervals; no inference.');return len(ms),len(paired)
if __name__=='__main__':verify(pathlib.Path(__file__).resolve().parent)
