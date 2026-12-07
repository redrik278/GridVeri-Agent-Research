import math, statistics as st
from datetime import datetime

def summarize(values):
    return {'peak':max(values),'mean':st.mean(values),'trend':(values[-1]-values[0])/max(values[0],1),'last':values[-1]}

def split_of(year):
    return 'development' if 2019<=year<=2020 else 'calibration' if year==2021 else 'test' if year==2022 else None

def event_from_rows(key,state,rows):
    if len(rows)<6: return None
    rows=sorted(rows,key=lambda x:x['hour'])
    if len({(r['peak'],r['duration']) for r in rows})!=1: return None
    first=rows[:6]; times=[datetime.fromisoformat(r['hour']) for r in first]
    if any((b-a).total_seconds()!=3600 for a,b in zip(times,times[1:])): return None
    p,d=first[0]['peak'],first[0]['duration']; values=[r['out'] for r in first]
    if not all(math.isfinite(v) and v>0 for v in values+[p,d]) or d<6 or p<max(values)-1e-6: return None
    if not all(0<=r['availability']<=100 for r in first): return None
    split=split_of(times[0].year)
    if not split: return None
    early={**summarize(values),'values':values,'state':state,'warning':sorted(set(w.strip() for r in first for w in r['warning'].split(';') if w.strip())), 'availability':[r['availability'] for r in first], 'start':times[0].isoformat(),'fips':key.split(':')[0]}
    return {'id':key,'split':split,'block':times[0].strftime('%Y-%m'),'early':early,'label':{'peak':p,'duration':d}}

def valid_prediction(p):
    try:
        v={k:float(p[k]) for k in ('peak','duration','early_peak','early_mean','confidence')}
        if not all(math.isfinite(x) for x in v.values()) or min(v['peak'],v['duration'],v['early_peak'],v['early_mean'])<=0 or not 0<=v['confidence']<=1: return None
        return v
    except (TypeError,KeyError,ValueError,OverflowError): return None

def success(pred,label):
    return bool(pred and all(abs(pred[k]-label[k])/label[k]<=.25 for k in ('peak','duration')))

def conformal_radius(errors,alpha=.1):
    n=len(errors); k=math.ceil((n+1)*(1-alpha))
    return sorted(errors)[k-1] if n and k<=n else None

def calibrate_confidence(c,pairs):
    group=[ok for s,ok in pairs if min(4,int(s*5))==min(4,int(c*5))]
    if not group: group=[ok for _,ok in pairs]
    return (sum(group)+1)/(len(group)+2)

def choose_threshold(pairs):
    # Calibration-only empirical joint risk constraint, not a finite-sample guarantee.
    if not pairs: return None
    for t in sorted(set(c for c,_ in pairs)):
        selected=[ok for c,ok in pairs if c>=t]
        if len(selected)>=10 and len(selected)>=.2*len(pairs) and sum(selected)/len(selected)>=.8: return t
    return None

def analog(q,dev,warning=True):
    if any(e['split']!='development' for e in dev): raise ValueError('Non-development analog')
    def distance(e):
        r=e['early']
        base=abs(math.log1p(q['peak'])-math.log1p(r['peak']))+abs(math.log1p(q['mean'])-math.log1p(r['mean']))+.15*min(10,abs(q['trend']-r['trend']))+.25*(q['state']!=r['state'])
        return base+(.3*(not bool(set(q.get('warning',[])) & set(r.get('warning',[])))) if warning else 0)
    nearest=sorted(dev,key=distance)[:15]
    if not nearest: raise ValueError('No development data')
    peaks=[e['label']['peak'] for e in nearest]; durations=[e['label']['duration'] for e in nearest]
    peak=max(q['peak'],st.median(peaks)); duration=max(6,st.median(durations)); dispersion=st.mean(abs(math.log(x/peak)) for x in peaks)+st.mean(abs(math.log(x/duration)) for x in durations)
    return {'peak':peak,'duration':duration,'dispersion':dispersion,'n':len(nearest),'examples':[{'id':e['id'],'early_peak':e['early']['peak'],'early_trend':e['early']['trend'],'label':e['label']} for e in nearest[:5]]}
