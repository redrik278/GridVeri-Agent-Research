"""Benchmark-first acquisition. Reference labels never enter model prompts."""
import csv, re, json, hashlib, collections, datetime as dt, pathlib, math, shutil
from . import data as d
ROOT=d.ROOT
DOE='https://electricconsumer.org/data/outages/oe417-events-2014-2023.csv'
YEARS=(2019,2020,2021,2022)
CAP={'development':24,'calibration':24,'test':48}
MIN={'development':16,'calibration':16,'test':30}
SPLIT={2019:'development',2020:'calibration',2021:'test',2022:'test'}
EIA930='https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/'
d.EAGLE.update({2019:('42547885','0ff77af0106486eb7bdc6c5051bd916a'),2020:('42547894','3b1e76e7ff0445da2b9a2fe4819c0e88'),2021:('42547891','b5a5912be793ca22dddcc73ca2c3379d'),2022:('42547897','0cd04f23ac90ec4ec20ce3a63dcfa25a')})

def category(s):
 s=str(s).lower(); weather=bool(re.search(r'\b(severe weather|weather or natural disaster|natural disaster|wild ?fires?|hurricane|tornado|ice storm|winter storm|thunderstorm|extreme heat|extreme cold)\b',s))
 non=bool(re.search(r'\b(equipment failure|equipment malfunction|system operations?|transmission (?:interruption|loss|failure)|generator loss|generation loss|fuel supply|cyber event|cyber attack|vandalism|suspicious activity|physical attack|sabotage|theft|operator error|electrical system separation|islanding)\b',s))
 if weather and non:return None
 if weather:return 'weather'
 if non:return 'non_weather'
 return None

def decode_states(s):
 found=set()
 for v in re.split(r'[,;|/\[\]\"\']+',str(s).upper()):
  v=v.strip();v=d.ABBR.get(v,v)
  if v in d.STATES:found.add(v)
 # Some exports separate postal codes by whitespace.
 if not found and re.fullmatch(r'[A-Z]{2}(?:\s+[A-Z]{2})+',str(s).strip().upper()):
  found={d.ABBR[t] for t in str(s).upper().split() if t in d.ABBR}
 return sorted(found)

def parse_csv(path):
 counts=collections.Counter();rows=[]
 with open(path,encoding='utf-8-sig',newline='') as f:
  rdr=csv.DictReader(f);required={'year','began','states','event_type','source_url','customers_affected','demand_loss_mw','start_date_missing'}
  if not required<=set(rdr.fieldnames or []):raise ValueError('DOE transcription schema mismatch: '+str(rdr.fieldnames))
  for i,r in enumerate(rdr,2):
   try:y=int(r['year'])
   except ValueError:continue
   if y not in YEARS:continue
   counts[f'{y}:raw']+=1
   if str(r['start_date_missing']).strip().lower() in ('1','true','yes'):counts['missing_date']+=1;continue
   text=r['began'].strip();day=None
   for fmt in ('%Y-%m-%d','%m/%d/%Y','%Y-%m-%d %H:%M:%S','%Y-%m-%dT%H:%M:%S','%m/%d/%Y %H:%M','%Y-%m-%d %H:%M','%b %d, %Y','%B %d, %Y'):
    try:day=dt.datetime.strptime(text,fmt).date();break
    except ValueError:pass
   if day is None:
    try:day=dt.datetime.fromisoformat(text.replace('Z','+00:00')).date()
    except ValueError:counts['unparsed_date']+=1;continue
   if day.year!=y:counts['year_mismatch']+=1;continue
   st=decode_states(r['states']);lab=category(r['event_type'])
   if not st or not lab:counts['unmapped_state_or_label']+=1;continue
   cust=d.number(r['customers_affected']);mw=d.number(r['demand_loss_mw']);impact='positive' if (cust or 0)>0 or (mw or 0)>0 else 'zero_or_unreported'
   # The scope includes reported disturbances without recorded customer interruption.
   ident=hashlib.sha256(f'{day}|{st}|{lab}|{i}'.encode()).hexdigest()[:18]
   rows.append({'id':ident,'date':day.isoformat(),'states':st,'gold':lab,'reported_type':r['event_type'],'reported_customers':cust,'reported_mw':mw,'impact':impact,'source':r['source_url'],'source_row':i,'split':SPLIT[y]})
  counts['eligible_before_dedup']=len(rows)
 rows=deduplicate(rows);counts['eligible_after_dedup']=len(rows)
 return rows,dict(counts)

def deduplicate(rows):
 by=collections.defaultdict(list)
 for r in rows:by[r['date']].append(r)
 out=[]
 for day,group in sorted(by.items()):
  # Remove conflicting and redundant overlapping contexts, including connected overlaps.
  todo=sorted(group,key=lambda x:x['id'])
  while todo:
   component=[todo.pop(0)];states=set(component[0]['states']);changed=True
   while changed:
    changed=False
    for r in todo[:]:
     if states.intersection(r['states']):component.append(r);todo.remove(r);states.update(r['states']);changed=True
   if len({r['gold'] for r in component})==1:out.append(component[0])
 return sorted(out,key=lambda r:(r['date'],r['id']))

def sample(rows):
 out=[]
 for sp,cap in CAP.items():
  pools={lab:[r for r in rows if r['split']==sp and r['gold']==lab] for lab in ('weather','non_weather')}
  n=min(cap,*(len(p) for p in pools.values()))
  for lab,pool in pools.items():
   by=collections.defaultdict(list)
   for r in pool:by[r['date'][:7]].append(r)
   for p in by.values():p.sort(key=lambda r:hashlib.sha256(('GV5-locked|'+r['id']).encode()).hexdigest())
   picked=[]
   while len(picked)<n:
    for month in sorted(by):
     if by[month] and len(picked)<n:picked.append(by[month].pop(0))
   out.extend(picked)
 return sorted(out,key=lambda r:(r['split'],r['date'],r['id']))

def audit(rows,with_evidence=False):
 details={};checks={}
 for sp,n in MIN.items():
  sub=[r for r in rows if r['split']==sp];months=len({r['date'][:7] for r in sub});counts=collections.Counter(r['gold'] for r in sub)
  details[sp]={'n':len(sub),'labels':dict(counts),'months':months,'dates':len({r['date'] for r in sub})}
  checks[sp+'_both_classes']=all(counts.get(l,0)>=n for l in ('weather','non_weather'))
  checks[sp+'_time_blocks']=months>=(8 if sp=='test' else 5)
  if with_evidence:
   for lab in ('weather','non_weather'):
    a=[r for r in sub if r['gold']==lab];cov=sum(bool(r['evidence']['outage']) and bool(r['evidence']['grid']) for r in a)/len(a) if a else 0
    details[sp][lab+'_numeric_source_coverage']=cov;checks[sp+'_'+lab+'_numeric_coverage']=cov>=.70
 checks['no_date_overlap_between_splits']=all(len({r['split'] for r in rows if r['date']==day})==1 for day in {r['date'] for r in rows})
 return {'pass':all(checks.values()),'checks':checks,'details':details,'note':'Thresholds are feasibility screens, not proof of power or representative sampling.'}

def grid_summary(rows):
 # Reported BA rows, not imputed totals. Aggregate only observed values; never treat missing as zero.
 seen=set();hours=collections.defaultdict(lambda:[0.,0.,0,0]);days=collections.defaultdict(list)
 for ba,t,dem,gen in rows:
  key=(ba,t)
  if key in seen:raise ValueError('Duplicate BA/hour in EIA-930 input: '+str(key))
  seen.add(key);v=hours[t]
  if dem is not None and math.isfinite(dem):v[0]+=dem;v[2]+=1
  if gen is not None and math.isfinite(gen):v[1]+=gen;v[3]+=1
 for t,v in hours.items():days[t[:10]].append(v)
 out={}
 for day,vs in days.items():
  ds=[v[0] for v in vs if v[2]];gs=[v[1] for v in vs if v[3]]
  if not ds or not gs:continue
  out[day]={'max_reported_demand_mw':max(ds),'max_reported_net_generation_mw':max(gs),'hours_observed':len(vs),'min_demand_reporting_bas':min(v[2] for v in vs),'min_generation_reporting_bas':min(v[3] for v in vs)}
 return out

def grid_daily(raw,year,dates,manifest):
 import pandas as pd
 rows=[]
 for half in ('Jan_Jun','Jul_Dec'):
  name=f'EIA930_BALANCE_{year}_{half}.csv';p=raw/name;manifest.append(d.fetch(EIA930+name,p))
  header=pd.read_csv(p,nrows=0);names={str(x).strip().lower():x for x in header.columns}
  req=['balancing authority','utc time at end of hour','demand (mw)','net generation (mw)']
  if not set(req)<=names.keys():raise ValueError('EIA930 schema mismatch: '+str(header.columns.tolist()))
  cols=[names[k] for k in req]
  for chunk in pd.read_csv(p,usecols=cols,chunksize=100000,low_memory=False):
   chunk=chunk[cols];t=pd.to_datetime(chunk[cols[1]],format='mixed',errors='coerce',utc=True).dt.strftime('%Y-%m-%d %H:%M');chunk=chunk.assign(_t=t);chunk=chunk[chunk._t.str[:10].isin(dates)]
   for ba,_,dem,gen,t in chunk.itertuples(index=False,name=None):
    if pd.isna(ba) or pd.isna(t):continue
    def num(x):
     try:x=float(x);return x if math.isfinite(x) else None
     except (TypeError,ValueError):return None
    rows.append((str(ba),t,num(dem),num(gen)))
 return grid_summary(rows)

def write(p,x):p.write_text(json.dumps(x,indent=2,allow_nan=False))

def prepare(out):
 raw=ROOT/'datasets_v5';raw.mkdir(exist_ok=True);out.mkdir(exist_ok=True);mp=out/'sources.json';cp=out/'cohort.json'
 if cp.exists() and mp.exists():
  m=json.loads(mp.read_text());c=json.loads(cp.read_text())
  for s in m:
   if d.digest(raw/s['path'])!=s['sha256']:raise RuntimeError('Frozen source changed: '+s['path'])
  if not audit(c,True)['pass']:raise RuntimeError('Frozen cohort fails gate')
  return c,m
 m=[];p=raw/'oe417-events-2014-2023.csv';m.append(d.fetch(DOE,p));write(mp,m)
 rows,parse_audit=parse_csv(p);chosen=sample(rows);first=audit(chosen);write(out/'benchmark_audit.json',{'parse':parse_audit,'population':audit(rows),'sample':first});write(out/'candidate_contexts.json',chosen)
 print('Pre-download benchmark gate:',json.dumps(first),flush=True)
 if not first['pass']:raise RuntimeError('BENCHMARK_INADEQUATE: no inference; see benchmark_audit.json')
 # Only download expensive sources after label adequacy succeeds.
 for y in YEARS:
  cs=[r for r in chosen if r['date'].startswith(str(y))]
  if not cs:continue
  print('Processing independent evidence for',y,len(cs),flush=True)
  storm=d.get_storm(raw,y,m);daily=d.outage_daily(raw,y,cs,m);grid=grid_daily(raw,y,{r['date'] for r in cs},m);write(mp,m)
  for c in cs:
   c['evidence']=d.evidence(c,storm,daily)
   # Trim narratives for low-memory model; keep actual excerpts.
   for typ in ('local','wide'):
    c['evidence'][typ]=[{**r,'text':r['text'][:350],'episode':r['episode'][:180]} for r in c['evidence'][typ][:3]]
   g=grid.get(c['date']);c['evidence']['grid']=[{'id':'GRID:'+c['date'],'source':'EIA-930','scope':'Lower-48 reporting BA sums, UTC day, partial reporting; not incident-local or utility impact',**g}] if g else []
  write(out/f'evidence_{y}.json',cs)
 second=audit(chosen,True);write(out/'benchmark_audit.json',{'parse':parse_audit,'population':audit(rows),'sample':first,'evidence':second});write(mp,m)
 if not second['pass']:raise RuntimeError('EVIDENCE_COVERAGE_INADEQUATE: no inference; see benchmark_audit.json')
 write(cp,chosen);return chosen,m
