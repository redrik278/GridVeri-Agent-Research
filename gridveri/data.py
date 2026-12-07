import math, csv, json, hashlib, urllib.request, sqlite3, random, os, time, shutil
from pathlib import Path
from datetime import datetime, timedelta
from .core import event_from_rows
from collections import Counter
FILE='Eagle_I_US_2024_with_VTEC_Updated.csv'
URL='https://zenodo.org/records/22651795/files/'+FILE+'?download=1'
MD5='b47a454b0c7f2e8047e870d3167a157c'
COLS=['fips_code','Hour','max_rolling_avg','state','new_event_no','evDur_Hr','Max_outage','source_completeness_pct','Matched_Events']
def digest(p,algorithm='sha256'):
    h=hashlib.new(algorithm)
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()
def acquire(root):
    d=root/'datasets'; d.mkdir(exist_ok=True); p=d/FILE
    if p.exists(): print('Using existing archive; verifying publisher checksum...',flush=True)
    if not p.exists():
        if shutil.disk_usage(d).free<3*1024**3: raise RuntimeError('At least 3 GB free needed for dataset and temporary database')
        tmp=p.with_suffix('.part')
        for attempt in range(3):
            try:
                req=urllib.request.Request(URL,headers={'User-Agent':'GridVeri-Agent/1.0 research downloader'})
                with urllib.request.urlopen(req,timeout=120) as src,open(tmp,'wb') as dst:
                    received=0; last_report=0
                    while True:
                        chunk=src.read(1024*1024)
                        if not chunk: break
                        dst.write(chunk); received+=len(chunk)
                        if received-last_report>=16*1024**2:
                            print(f'Downloaded {received/1024**2:.1f} MiB',flush=True); last_report=received
                if digest(tmp,'md5')!=MD5: raise ValueError('Publisher MD5 mismatch')
                tmp.replace(p); break
            except Exception as e:
                print('Download attempt',attempt+1,str(e),flush=True)
                if attempt==2: raise
                time.sleep(3)
    if digest(p,'md5')!=MD5: raise ValueError(f'Invalid publisher MD5: remove or replace {p}')
    (d/'manifest.json').write_text(json.dumps({'url':URL,'doi':'10.5281/zenodo.22651795','md5':MD5,'sha256':digest(p),'bytes':p.stat().st_size},indent=2))
    return p

def parse_row(r):
    t=datetime.fromisoformat(r['Hour'].strip().replace('Z','+00:00'))
    if not 2019<=t.year<=2024: return None
    fips=str(int(float(r['fips_code']))).zfill(5); event=str(int(float(r['new_event_no'])))
    vals=[float(r[k]) for k in ('max_rolling_avg','source_completeness_pct','Max_outage','evDur_Hr')]
    if not all(math.isfinite(v) for v in vals): raise ValueError('Nonfinite source')
    return (fips+':'+event,r['state'],t.isoformat(),vals[0],vals[1],r['Matched_Events'],vals[2],vals[3])

def build(root,p,seed=42,dev_n=3000,cal_n=80,test_n=240):
    out=root/'datasets'/'cohort.json'; fingerprint={'source_md5':MD5,'seed':seed,'development':dev_n,'calibration':cal_n,'test':test_n,'schema':3,'years':{'development':[2019,2020],'calibration':[2021],'test':[2022]}}
    if out.exists():
        obj=json.loads(out.read_text())
        if obj['config']==fingerprint and (root/'datasets'/'coverage_audit.json').exists():
            print('Reusing verified cohort:',obj['eligible_by_split'],flush=True); return obj
    db=root/'datasets'/'staging.sqlite'; db.unlink(missing_ok=True)
    con=sqlite3.connect(db)
    con.execute('PRAGMA journal_mode=OFF'); con.execute('PRAGMA synchronous=OFF'); con.execute('CREATE TABLE records(k TEXT,state TEXT,hour TEXT,out REAL,availability REAL,warning TEXT,peak REAL,duration REAL)')
    print('Scanning archive and building indexed event groups...',flush=True)
    source_years=Counter(); eligible_years=Counter(); first_hour=None; last_hour=None
    counts={'read':0,'invalid':0,'outside_period':0,'eligible':0,'rejected':0}; batch=[]
    with open(p,encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not set(COLS).issubset(reader.fieldnames or []): raise ValueError(f'Unexpected CSV schema: {reader.fieldnames}')
        for r in reader:
            counts['read']+=1
            if counts['read']%250000==0: print(f"Scanned {counts['read']:,} CSV rows",flush=True)
            try:
                stamp=datetime.fromisoformat(r['Hour'].strip().replace('Z','+00:00')).isoformat()
                source_years[stamp[:4]]+=1
                first_hour=stamp if first_hour is None else min(first_hour,stamp)
                last_hour=stamp if last_hour is None else max(last_hour,stamp)
                row=parse_row(r)
            except (ValueError,TypeError,OverflowError,KeyError): counts['invalid']+=1; continue
            if row is None: counts['outside_period']+=1; continue
            batch.append(row)
            if len(batch)>=20000: con.executemany('INSERT INTO records VALUES(?,?,?,?,?,?,?,?)',batch); batch.clear()
    con.executemany('INSERT INTO records VALUES(?,?,?,?,?,?,?,?)',batch); con.commit()
    print('Indexing parsed observations...',flush=True)
    con.execute('CREATE INDEX idx_records ON records(k,hour)')
    pools={k:[] for k in ('development','calibration','test')}; seen={k:0 for k in pools}; rng=random.Random(seed); caps={'development':dev_n,'calibration':cal_n,'test':test_n}
    def add(key,state,rows):
        if not rows: return
        e=event_from_rows(key,state,rows)
        if e is None: counts['rejected']+=1; return
        # Exclude events starting on first/last day of year; avoid split-boundary ambiguities.
        if e['early']['start'][5:10] in ('01-01','12-31') or len({r['hour'][:4] for r in rows})!=1 or (datetime.fromisoformat(e['early']['start'])+timedelta(hours=e['label']['duration'])).year!=int(e['early']['start'][:4]): counts['rejected']+=1; return
        counts['eligible']+=1; eligible_years[e['early']['start'][:4]]+=1; s=e['split']; seen[s]+=1
        if len(pools[s])<caps[s]: pools[s].append(e)
        else:
            i=rng.randrange(seen[s]);
            if i<caps[s]: pools[s][i]=e
    print('Selecting eligible incidents for 2019–2020 / 2021 / 2022...',flush=True)
    last=None; rows=[]; state=None; scanned_groups=0
    for k,s,h,o,a,w,peak,duration in con.execute('SELECT * FROM records ORDER BY k,hour'):
        if k!=last:
            add(last,state,rows); rows=[]; last=k; state=s; scanned_groups+=1
            if scanned_groups%25000==0: print(f'Examined {scanned_groups:,} event groups; eligible {seen}',flush=True)
        rows.append({'hour':h,'out':o,'availability':a,'warning':w,'peak':peak,'duration':duration})
    add(last,state,rows); con.close(); db.unlink(missing_ok=True)
    audit={'config':fingerprint,'source_rows_by_year':dict(sorted(source_years.items())), 'first_source_hour':first_hour,'last_source_hour':last_hour,'eligible_by_year':dict(sorted(eligible_years.items())), 'eligible_by_split':seen,'selected_by_split':{s:len(v) for s,v in pools.items()},'counts':counts}
    audit_path=root/'datasets'/'coverage_audit.json'
    tmp=audit_path.with_suffix('.tmp'); tmp.write_text(json.dumps(audit,indent=2)); tmp.replace(audit_path)
    print('Coverage audit:',json.dumps(audit),flush=True)
    if any(len(pools[s])<caps[s] for s in pools): raise RuntimeError(f'Insufficient eligible events: {seen}; required {caps}. See {audit_path}. No automatic split changes.')
    obj={'config':fingerprint,'counts':counts,'eligible_by_split':seen,'splits':pools}
    tmp=out.with_suffix('.tmp'); tmp.write_text(json.dumps(obj,allow_nan=False)); tmp.replace(out)
    return obj
