"""Public-source, retrospective incident evidence acquisition. No gold labels in evidence payloads."""
import io, csv, gzip, hashlib, json, re, subprocess, datetime as dt, collections, pathlib, math
ROOT=pathlib.Path(__file__).resolve().parents[1]
NOAA='https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/'
EIA={2023:'https://www.eia.gov/electricity/monthly/epm_table_grapher.php?t=epmt_b_2',2024:'https://www.eia.gov/electricity/monthly/epm_table_grapher.php?t=epmt_b_1'}
EAGLE={2023:('44574907','4ef3f9290884b4151a43333d28f67369'),2024:('53581661','13183facf56c196c061a238303c87973')}
STATES='Alabama|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming|District of Columbia'.upper().split('|')
ABBR='AL AZ AR CA CO CT DE FL GA ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC'.split(); ABBR=dict(zip(ABBR,STATES))

def digest(path,kind='sha256'):
 h=hashlib.new(kind)
 with open(path,'rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
 return h.hexdigest()
def fetch(url,path,md5=None):
 path=pathlib.Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 if not path.exists():
  tmp=path.with_suffix(path.suffix+'.part')
  print('Downloading',url,flush=True)
  subprocess.run(['curl','-fL','--retry','3','--connect-timeout','30','--max-time','14400','-o',str(tmp),url],check=True)
  if md5 and digest(tmp,'md5')!=md5: raise RuntimeError('Publisher checksum mismatch: '+str(tmp))
  tmp.replace(path)
 if md5 and digest(path,'md5')!=md5: raise RuntimeError('Publisher checksum mismatch: '+str(path))
 return {'url':url,'path':path.name,'sha256':digest(path),'bytes':path.stat().st_size,'publisher_md5':md5}
def label(text):
 # Extract reported event type only; alert criteria may contain negated weather terms.
 parts=re.split(r'--+|-(?=Severe Weather|Suspicious Activity|Cyber Event|Equipment Failure|System Operations|Other|Unknown)',str(text),flags=re.I)
 if len(parts)<2:return None
 s=parts[-1].strip().lower()
 if s in ('severe weather','weather or natural disaster','weather','natural disaster'):return 'weather'
 if any(w in s for w in ('suspicious','vandalism','theft','cyber','generator loss','equipment failure','system operations','transmission loss','fuel supply','operator error')):return 'non_weather'
 return None

def states(area):
 # State headings are followed by a colon; also accept exact state-only list elements.
 # Do not misread Washington County in Oregon as Washington state.
 found=[]; s=str(area).upper()
 pattern=r'\b(?:'+ '|'.join(re.escape(x) for x in sorted(STATES,key=len,reverse=True))+r')\s*:'
 for m in re.finditer(pattern,s):
  name=m.group().rstrip(':').strip()
  if name not in found:found.append(name)
 if not found:
  for token in re.split(r'[,;]',s):
   name=token.strip()
   if name in STATES and name not in found:found.append(name)
 return found

def number(s):
 try:
  x=float(str(s).replace(',','').strip());return x if math.isfinite(x) and x>=0 else None
 except (ValueError,TypeError):return None

def parse_reports(rows,year):
 out={}; ambiguous=set()
 for r in rows:
  if len(r)!=11 or str(r[0]).strip() not in (str(year),str(float(year))):continue
  match=re.search(r'\d{1,2}/\d{1,2}/\d{4}',str(r[2]))
  if not match:continue
  day=dt.datetime.strptime(match.group(),'%m/%d/%Y').date().isoformat()
  if not day.startswith(str(year)):continue
  st=states(r[7]); gold=label(r[8]); mw=number(r[9]); cust=number(r[10])
  # Exclude no-impact/unknown-impact reports, and ambiguous labels; focus on actual interruptions.
  if not st or not gold or not ((mw or 0)>0 or (cust or 0)>0):continue
  # Date+state only is the agent's query; identical observable contexts must not receive contradictory gold labels.
  key=day+'|'+','.join(sorted(st)); ident=hashlib.sha256(key.encode()).hexdigest()[:16]
  c={'id':ident,'date':day,'states':sorted(st),'gold':gold,'reported_type':str(r[8]).split('--')[-1],'reported_customers':cust,'reported_mw':mw,'source':EIA[year]}
  if key in out and out[key]['gold']!=gold:ambiguous.add(key)
  out.setdefault(key,c)
 return sorted([v for k,v in out.items() if k not in ambiguous],key=lambda c:(c['date'],c['id']))

def read_report_tables(path):
 """Normalize legacy HTML bytes in memory; retain the hashed raw source unchanged.

 UTF-8 sequences are preserved. Isolated invalid UTF-8 bytes are decoded with
 Windows-1252 (e.g. A0 non-breaking space). Undefined bytes fail explicitly.
 This is a narrowly scoped repair for EIA HTML, not a general charset detector.
 """
 import pandas as pd
 raw=pathlib.Path(path).read_bytes()
 text=raw.decode('utf-8-sig',errors='surrogateescape')
 repaired=sum(0xDC80<=ord(c)<=0xDCFF for c in text)
 if repaired:
  text=''.join(bytes([ord(c)-0xDC00]).decode('cp1252') if 0xDC80<=ord(c)<=0xDCFF else c for c in text)
  print(f'EIA HTML: normalized {repaired:,} legacy byte(s) in {pathlib.Path(path).name}; raw file unchanged',flush=True)
 return pd.read_html(io.StringIO(text.replace('\u00a0',' ')),flavor='lxml',encoding='utf-8')

def get_reports(raw,year,manifest):
 path=raw/f'eia_{year}.html';manifest.append(fetch(EIA[year],path))
 tables=read_report_tables(path); rows=[]
 for t in tables:
  if t.shape[1]==11: rows+=t.values.tolist()
 cases=parse_reports(rows,year)
 if not cases:raise RuntimeError(f'No eligible EIA cases in {year}; inspect HTML/schema and do not invent labels')
 return cases

def storm_matches(c,records,days):
 day=dt.date.fromisoformat(c['date']); lo=(day-dt.timedelta(days=days)).isoformat();hi=(day+dt.timedelta(days=days)).isoformat()
 return [r for r in records if r['state'] in c['states'] and r['begin']<=hi and r['end']>=lo]
POWER=re.compile(r'power (?:outage|outages|line|lines|pole|poles|loss)|(?:lost|without) power|electric(?:ity|al) (?:service|outage)|customers? (?:were )?without',re.I)
def get_storm(raw,year,manifest):
 idx=raw/'noaa_index.html'
 if not idx.exists():fetch(NOAA,idx)
 if not any(m['path']==idx.name for m in manifest):manifest.append(fetch(NOAA,idx))
 names=sorted(set(re.findall(r'StormEvents_details-ftp_v1\.0_d'+str(year)+r'_c\d{8}\.csv\.gz',idx.read_text(errors='replace'))))
 if not names:raise RuntimeError(f'NOAA details file not listed for {year}')
 path=raw/names[-1];manifest.append(fetch(NOAA+names[-1],path)); out=[]
 def date(s):
  try:return dt.datetime.strptime(s.split()[0],'%d-%b-%y').date().isoformat()
  except (ValueError,IndexError):return None
 with gzip.open(path,'rt',encoding='latin1',newline='') as f:
  rdr=csv.DictReader(f); required={'EVENT_ID','STATE','BEGIN_DATE_TIME','END_DATE_TIME','EVENT_TYPE','EVENT_NARRATIVE','EPISODE_NARRATIVE'}
  if not required<=set(rdr.fieldnames or []):raise RuntimeError('NOAA schema mismatch')
  for r in rdr:
   b=date(r['BEGIN_DATE_TIME']);e=date(r['END_DATE_TIME']) or b
   if not b:continue
   # Event narrative prioritized; episode narrative is wider-area context, not independent evidence.
   txt=' '.join((r['EVENT_NARRATIVE'] or '').split()); ep=' '.join((r['EPISODE_NARRATIVE'] or '').split())
   out.append({'id':'NOAA:'+r['EVENT_ID'],'state':r['STATE'].upper(),'begin':b,'end':e,'type':r['EVENT_TYPE'],'text':txt[:900],'episode':ep[:450]})
 return out

def summarize_outage(rows):
 agg=collections.defaultdict(float)
 for ts,n in rows:agg[ts]+=n
 return {'peak':max(agg.values()) if agg else None,'quarter_hours_observed':len(agg),'observed_customer_hours':sum(agg.values())/4 if agg else None}

def normalize_timestamps(series):
 import pandas as pd
 # Source documents use MM/DD/YY HH:MM UTC; also accept ISO timestamps.
 parsed=pd.to_datetime(series,format='mixed',errors='coerce',utc=True)
 return parsed.dt.strftime('%Y-%m-%d %H:%M')

def outage_daily(raw,year,cases,manifest):
 import pandas as pd
 fid,md5=EAGLE[year];p=raw/f'eaglei_outages_{year}.csv';manifest.append(fetch('https://ndownloader.figshare.com/files/'+fid,p,md5))
 # State/date and quarter-hour aggregates, not utility-specific impact; no imputation.
 needed={(s,c['date']) for c in cases for s in c['states']}; head=pd.read_csv(p,nrows=0);names={str(k).strip().lower():k for k in head.columns}
 def col(opts):
  for k in opts:
   if k in names:return names[k]
  raise RuntimeError('EAGLE schema mismatch: '+str(list(head.columns)))
 state=col(['state','state_name','state_abbreviation']);ts=col(['run_start_time','timestamp','datetime','time']);n=col(['customers_out','customers_outage','outage_count','sum']);fips=col(['fips_code','fips','county_fips'])
 result=collections.defaultdict(dict); count=0
 for chunk in pd.read_csv(p,usecols=[state,ts,n,fips],chunksize=250000,dtype={state:str,ts:str,fips:str},low_memory=False):
  count+=len(chunk); chunk=chunk.rename(columns={state:'state',ts:'ts',n:'n',fips:'fips'}); chunk['state']=chunk.state.str.upper().str.strip().map(lambda x:ABBR.get(x,x));chunk['ts']=normalize_timestamps(chunk.ts);chunk['day']=chunk.ts.str[:10]
  chunk=chunk[[ (s,d) in needed for s,d in zip(chunk.state,chunk.day) ]];chunk['n']=pd.to_numeric(chunk.n,errors='coerce');chunk=chunk[chunk.n.notna() & (chunk.n>=0) & chunk.fips.notna()];chunk['ts']=chunk.ts.str[:16]
  # Maximum within identical county/time cells avoids double-counting repeated records across chunks.
  for (s,d,t,f),v in chunk.groupby(['state','day','ts','fips']).n.max().items():
   cell=result[(s,d)]; k=(t,f);cell[k]=max(cell.get(k,0),float(v))
  if count%2500000==0: print(f'EAGLE {year}: scanned {count:,} rows',flush=True)
 if not result:raise RuntimeError(f'No raw EAGLE-I date/state matches in {year}; inspect date format and state coverage')
 out={}
 for (s,d),cell in result.items():out[(s,d)]=summarize_outage([(t,v) for (t,f),v in cell.items()])
 return out

def evidence(c,storm,daily):
 def weather(days,exclude=()):
  a=[r for r in storm_matches(c,storm,days) if r['id'] not in exclude];a.sort(key=lambda r:(not bool(POWER.search(r['text'])),r['begin']!=c['date'],r['id']))
  return [{**r,'source':'NOAA Storm Events','scope':'state/date overlap, not proof of cause'} for r in a[:4]]
 local=weather(0);wide=weather(1,{x['id'] for x in local})
 o=[{'id':f'OUT:{s}:{c["date"]}','state':s,'date':c['date'],'source':'ORNL EAGLE-I','scope':'state-day UTC aggregate of observed counties; not incident or utility total',**daily[(s,c['date'])]} for s in c['states'] if (s,c['date']) in daily]
 return {'local':local,'wide':wide,'outage':o}

def prepare(out):
 raw=ROOT/'datasets_v4';raw.mkdir(exist_ok=True); path=out/'cohort.json'; mp=out/'sources.json'
 if path.exists() and mp.exists():
  manifest=json.loads(mp.read_text());
  for m in manifest:
   if not (raw/m['path']).exists() or digest(raw/m['path'])!=m['sha256']:raise RuntimeError('Frozen source missing/changed: '+m['path'])
  return json.loads(path.read_text())
 manifest=[]; allcases=[]
 for year in (2023,2024):
  cases=get_reports(raw,year,manifest); print('Eligible incident contexts',year,len(cases),flush=True)
  storms=get_storm(raw,year,manifest);daily=outage_daily(raw,year,cases,manifest)
  for c in cases:c['evidence']=evidence(c,storms,daily);c['split']='development' if year==2023 and c['date'][5:7]<'07' else 'calibration' if year==2023 else 'test';allcases.append(c)
 counts=collections.Counter(c['split'] for c in allcases); print('Cohort',dict(counts),flush=True)
 (out/'cohort_audit.json').write_text(json.dumps({'counts':dict(counts),'by_split_label':dict(collections.Counter(c['split']+'|'+c['gold'] for c in allcases)),'source_date_range':{str(y):[min(c['date'] for c in allcases if c['date'].startswith(str(y))),max(c['date'] for c in allcases if c['date'].startswith(str(y)))] for y in (2023,2024)}},indent=2))
 if min(counts.get(s,0) for s in ('development','calibration','test'))<5:raise RuntimeError('Insufficient eligible contexts; see audit')
 mp.write_text(json.dumps(manifest,indent=2)); path.write_text(json.dumps(allcases,indent=2));return allcases
