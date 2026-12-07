import csv,hashlib,pathlib,json,collections,math
R=pathlib.Path(__file__).resolve().parent
for line in (R/'SHA256SUMS').read_text().splitlines():
 h,n=line.split('  ',1);assert hashlib.sha256((R/n).read_bytes()).hexdigest()==h,n
for version,n in [('v51',3840),('v6',896),('v7',800)]:
 rows=list(csv.DictReader((R/'derived'/f'{version}_classification.csv').open()));assert len(rows)==n
 groups=collections.defaultdict(list)
 for r in rows:
  if r['split']=='test':groups[(r['model'],r['method'])].append(r)
 metrics=list(csv.DictReader((R/f'results_{version}'/'metrics.csv').open()));count=0
 for m in metrics:
  if m['split']!='test':continue
  rr=groups[(m.get('model',''),m['method'])];assert len(rr)==int(m['n']),m
  recalls=[]
  for g in ('weather','non_weather'):
   ss=[x for x in rr if x['gold']==g];assert ss;recalls.append(sum(x['label']==g for x in ss)/len(ss))
  assert math.isclose(sum(recalls)/2,float(m['balanced_accuracy']),abs_tol=1e-8),m
  count+=1
 print(version,len(rows),'trial rows;',count,'test metrics reproduced from archived labels')
print('Public snapshot verification passed; no inference performed.')
