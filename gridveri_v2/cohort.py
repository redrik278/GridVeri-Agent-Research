"""Separate historical holdout, never reads the v1 cohort or trial labels."""
import csv, json, math, random, sqlite3, statistics as st
from collections import Counter
from datetime import datetime, timedelta
from gridveri.data import COLS, digest
from gridveri.core import summarize

def year_split(year): return {2015:'train',2016:'development',2017:'calibration',2018:'test'}.get(year)
def event(key,rows):
    if len(rows)<6: return None
    first=rows[:6]; times=[datetime.fromisoformat(r[1]) for r in first]; start=times[0]
    if not year_split(start.year) or start.strftime('%m-%d') in ('01-01','12-31'): return None
    if len({r[1][:4] for r in rows})!=1 or len({(r[5],r[6]) for r in rows})!=1: return None
    if any((b-a).total_seconds()!=3600 for a,b in zip(times,times[1:])): return None
    peak,dur=first[0][5:7]; vals=[r[2] for r in first]; av=[r[3] for r in first]
    if not all(math.isfinite(v) and v>0 for v in vals+[peak,dur]) or dur<6 or peak<max(vals)-1e-6 or not all(0<=v<=100 for v in av): return None
    if (start+timedelta(hours=dur)).year!=start.year: return None
    return {'id':key,'split':year_split(start.year),'block':start.strftime('%Y-%m'),'early':{**summarize(vals),'values':vals,'availability':av,'warning':sorted({x.strip() for r in first for x in r[4].split(';') if x.strip()}),'state':first[0][0],'fips':key.split(':')[0],'start':start.isoformat()},'label':[peak,dur]}

def build(root,source,caps,seed=20261129):
    root.mkdir(parents=True,exist_ok=True); cache=root/'cohort.json'; config={'source_sha256':digest(source),'caps':caps,'seed':seed,'schema':1,'years':{str(y):year_split(y) for y in range(2015,2019)}}
    if cache.exists():
        obj=json.loads(cache.read_text())
        if obj['config']==config: print('Reusing V2 frozen cohort',flush=True); return obj
        raise RuntimeError('Existing V2 cohort differs; use a new output directory, not an overwritten holdout.')
    db=root/'scan.sqlite'; db.unlink(missing_ok=True); con=sqlite3.connect(db); con.execute('PRAGMA journal_mode=OFF'); con.execute('PRAGMA synchronous=OFF'); con.execute('CREATE TABLE obs(k TEXT,state TEXT,hour TEXT,o REAL,a REAL,w TEXT,p REAL,d REAL)'); counts=Counter(); buf=[]
    try:
        with open(source,encoding='utf-8-sig',newline='') as f:
            reader=csv.DictReader(f)
            if not set(COLS)<=set(reader.fieldnames or []): raise ValueError('Unexpected source columns')
            for r in reader:
                counts['rows']+=1
                if counts['rows']%250000==0: print('V2 rows scanned:',counts['rows'],flush=True)
                try:
                    stamp=datetime.fromisoformat(r['Hour'].strip().replace('Z','+00:00')); split=year_split(stamp.year)
                    # Include all years in index to detect event groups spanning partitions.
                    k=str(int(float(r['fips_code']))).zfill(5)+':'+str(int(float(r['new_event_no'])))
                    v=[float(r[x]) for x in ('max_rolling_avg','source_completeness_pct','Max_outage','evDur_Hr')]
                    if not all(math.isfinite(x) for x in v): raise ValueError('nonfinite')
                    buf.append((k,r['state'],stamp.isoformat(),v[0],v[1],r['Matched_Events'],v[2],v[3])); counts['year_'+str(stamp.year)]+=1
                except (ValueError,TypeError,OverflowError,KeyError): counts['invalid']+=1; continue
                if len(buf)>=20000: con.executemany('INSERT INTO obs VALUES(?,?,?,?,?,?,?,?)',buf); buf.clear()
        con.executemany('INSERT INTO obs VALUES(?,?,?,?,?,?,?,?)',buf); con.commit(); print('V2 indexing observations',flush=True); con.execute('CREATE INDEX idx ON obs(k,hour)')
        pools={k:[] for k in caps}; eligible=Counter(); rng=random.Random(seed)
        def consume(key,rs):
            if not rs or not year_split(int(rs[0][1][:4])): return
            e=event(key,rs)
            if e is None: counts['rejected']+=1; return
            s=e['split']; eligible[s]+=1; n=eligible[s]; pool=pools[s]
            if len(pool)<caps[s]: pool.append(e)
            else:
                j=rng.randrange(n)
                if j<caps[s]: pool[j]=e
        last=None; rs=[]
        for k,*r in con.execute('SELECT * FROM obs ORDER BY k,hour'):
            if k!=last:
                consume(last,rs); rs=[]; last=k; counts['groups']+=1
                if counts['groups']%100000==0: print('V2 groups:',counts['groups'],dict(eligible),flush=True)
            rs.append(r)
        consume(last,rs)
    finally: con.close(); db.unlink(missing_ok=True)
    audit={'config':config,'counts':dict(counts),'eligible':dict(eligible),'selected':{s:len(v) for s,v in pools.items()}}
    (root/'coverage_audit.json').write_text(json.dumps(audit,indent=2)); print('V2 cohort audit',json.dumps(audit),flush=True)
    if any(len(pools[s])!=caps[s] for s in caps): raise RuntimeError('Insufficient eligible cases; see coverage audit; no automatic split change')
    for s in pools: pools[s].sort(key=lambda e:(e['early']['start'],e['id']))
    obj={**audit,'splits':pools}; tmp=cache.with_suffix('.tmp'); tmp.write_text(json.dumps(obj,allow_nan=False)); tmp.replace(cache); return obj
