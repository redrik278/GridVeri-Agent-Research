import math, statistics as st, json, time
from collections import Counter
import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.ensemble import HistGradientBoostingRegressor, ExtraTreesRegressor
from sklearn.isotonic import IsotonicRegression
from gridveri.agent import Ollama, ask_prediction, OUTPUT
from gridveri.core import conformal_radius

def bounded(pred,early,upper):
    if not all(math.isfinite(float(x)) for x in pred): raise ValueError('nonfinite prediction')
    return [float(min(max(float(p),lo),max(lo,hi))) for p,lo,hi in zip(pred,[early,6],upper)]
def combine(a,b): return [math.sqrt(x*y) for x,y in zip(a,b)]
def uncertainty(a,b,availability): return float(sum(abs(math.log(x/y)) for x,y in zip(a,b))/2+(1-availability/100))
def route(score,threshold): return score>=threshold

def features(q,weather):
    vals=q['values']; peak=max(vals); d={f'log_obs_{i}':math.log1p(v) for i,v in enumerate(vals)}
    d.update({f'rel_obs_{i}':v/peak for i,v in enumerate(vals)})
    d.update(log_peak=math.log1p(peak),log_mean=math.log1p(st.mean(vals)),log_last=math.log1p(vals[-1]),avail_mean=st.mean(q['availability']),avail_min=min(q['availability']),month=int(q['start'][5:7]),state=q['state'])
    if weather:
        for w in q['warning']: d['warning:'+w]=1
    return d

class Tools:
    def __init__(self,train):
        if any(e['split']!='train' for e in train): raise ValueError('Training data partition violation')
        self.train=train; self.y=np.array([e['label'] for e in train],dtype=float); self.upper=list(np.max(self.y,axis=0)); self.med=float(np.median(self.y[:,1])); self.models={}
        self.analog_x=np.array([self.avector(e['early']) for e in train]); self.states=np.array([e['early']['state'] for e in train]); self.warning=[set(e['early']['warning']) for e in train]; self.early_peaks=np.array([e['early']['peak'] for e in train]); self.ratios=self.y[:,0]/self.early_peaks
        y=np.column_stack([np.log(self.ratios),np.log(self.y[:,1])]);
        for kind,weather in [('gb',False),('weather',True),('trees',False)]:
            vec=DictVectorizer(sparse=False); x=vec.fit_transform([features(e['early'],weather) for e in train]); models=[]
            for j in range(2):
                m=ExtraTreesRegressor(n_estimators=100,min_samples_leaf=8,n_jobs=1,random_state=42) if kind=='trees' else HistGradientBoostingRegressor(max_iter=100,max_leaf_nodes=15,min_samples_leaf=25,l2_regularization=1,random_state=42)
                m.fit(x,y[:,j]); models.append(m)
            self.models[kind]=(vec,models,weather)
    @staticmethod
    def avector(q):
        return [math.log1p(q['peak']),math.log1p(q['mean']),*[v/q['peak'] for v in q['values']],st.mean(q['availability'])/100]
    def predict(self,q,kind,weather=True):
        if kind=='persistence': p=[q['peak'],self.med]
        elif kind=='analog':
            v=np.array(self.avector(q)); dist=np.abs(self.analog_x-v); dist=dist@np.array([1,1,.35,.35,.35,.35,.35,.35,.3]); dist+=.25*(self.states!=q['state'])
            if weather and q['warning']:
                w=set(q['warning']); dist+=.3*np.array([not bool(w&x) for x in self.warning])
            ids=np.argsort(dist,kind='stable')[:25]; p=[q['peak']*float(np.median(self.ratios[ids])),float(np.median(self.y[ids,1]))]
        else:
            vec,models,w=self.models[kind]; x=vec.transform([features(q,w)]); raw=[float(np.exp(m.predict(x)[0])) for m in models]; p=[q['peak']*raw[0],raw[1]]
        return bounded(p,q['peak'],self.upper)

def choose_action(llm,prompt,allowed):
    schema={'type':'object','properties':{'action':{'type':'string','enum':allowed}},'required':['action'],'additionalProperties':False}
    for i in range(2):
        a=llm.ask(prompt+('\nReturn one valid action exactly.' if i else ''),schema=schema).get('action')
        if a in allowed: return a
    raise ValueError('Invalid constrained action')

DETERMINISTIC=['persistence','analog','gb','trees','weather','fixed_fusion','heuristic']
POLICIES=['agent','always_agent','no_weather','no_verify','direct_llm','rag_llm']

def initial(q,tools):
    p=tools.predict(q,'gb'); base=tools.predict(q,'persistence'); return p,uncertainty(p,base,st.mean(q['availability']))

def execute(q,tools,policy,threshold,llm=None):
    # LLM only chooses whitelisted tools and blend actions, never numeric targets.
    base,u=initial(q,tools); actions=[]; used=[]; history={}; availability=st.mean(q['availability']); p=base
    if policy in ('persistence','analog','gb','trees','weather'):
        p=tools.predict(q,policy); actions=[policy]; u=uncertainty(p,base,availability) if policy!='gb' else u
    elif policy=='fixed_fusion':
        a=tools.predict(q,'analog'); b=tools.predict(q,'weather'); p=combine(combine(base,a),b); actions=['analog','weather']; u=max(uncertainty(base,a,availability),uncertainty(base,b,availability))
    elif policy=='heuristic':
        if route(u,threshold):
            kind='weather' if q['warning'] and availability>=80 else 'analog'; a=tools.predict(q,kind); p=combine(base,a); actions=[kind,'blend']; u=uncertainty(base,a,availability)
    elif policy in ('direct_llm','rag_llm'):
        context={'first_six_observations':q['values'],'availability':q['availability'],'state':q['state'],'archived_warning_overlap':q['warning']}
        if policy=='rag_llm': context['historical_analog_estimate']=tools.predict(q,'analog'); actions=['analog']
        answer=ask_prediction(llm,json.dumps(context)+'\n'+OUTPUT); p=[answer['peak'],answer['duration']]; u=1-answer['confidence']
    elif policy in POLICIES:
        if policy=='always_agent' or route(u,threshold):
            no_weather=policy=='no_weather'; avail=['analog','trees']+([] if no_weather else ['weather']); context={'first_six_observations':q['values'],'availability':q['availability'],'numeric_initial':base,'uncertainty_proxy':u,'state':q['state']}
            if not no_weather: context['warning_overlap']=q['warning']
            for _ in range(2):
                allowed=[k for k in avail if k not in used]+['finish']; prompt=json.dumps({'evidence':context,'current_estimate':p,'tool_outputs':history,'allowed':allowed})+'\nChoose one useful evidence tool or finish. analog retrieves similar historical cases; trees is independent numerical model; weather uses recorded warning overlap. Never infer causation. Choose based on observed uncertainty, not tool order.'
                action=choose_action(llm,prompt,allowed); actions.append(action)
                if action=='finish': break
                a=tools.predict(q,action,weather=not no_weather); used.append(action); history[action]=a; disagreement=uncertainty(p,a,availability); context['latest_tool_estimate']=a; context['latest_disagreement']=disagreement
                choice=choose_action(llm,json.dumps({'evidence':context,'current':p,'alternative':a})+'\nChoose keep, use_tool, or blend. Do not output numbers.',['keep','use_tool','blend']); actions.append(choice)
                if choice=='use_tool': p=a
                elif choice=='blend': p=combine(p,a)
                if policy!='no_verify' and disagreement>1.0:
                    # Numerical safeguard: geometric pooling of conflicting positive candidates, not an LLM guess.
                    p=combine(base,a); actions.append('conflict_pool')
                u=max(disagreement,uncertainty(p,base,availability))
                if u<threshold: break
    else: raise ValueError('unknown policy')
    return bounded(p,q['peak'],tools.upper),float(u),actions

def correct(r):
    return bool(r.get('prediction') and all(abs(x-y)/y<=.25 for x,y in zip(r['prediction'],r['label'])))
def fit_calibration(rows):
    # First half fits a monotone empirical probability; second half chooses threshold.
    n=len(rows)//2; fit=[r for r in rows[:n] if r['prediction']]; select=rows[n:]
    if not fit: return {'x':[],'y':[],'threshold':None,'radii':[None,None],'fit_n':0,'select_n':len(select),'select_coverage':0}
    iso=IsotonicRegression(increasing=False,out_of_bounds='clip').fit([r['score'] for r in fit],[int(correct(r)) for r in fit]); c={'x':iso.X_thresholds_.tolist(),'y':iso.y_thresholds_.tolist(),'threshold':None,'fit_n':len(fit),'select_n':len(select),'select_coverage':0}
    probs=[(probability(r,c),correct(r)) for r in select if r['prediction']]
    for t in sorted({p for p,_ in probs}):
        s=[ok for p,ok in probs if p>=t]
        if len(s)>=max(10,math.ceil(.2*len(select))) and st.mean(s)>=.8: c['threshold']=t; c['select_coverage']=len(s)/len(select); break
    c['radii']=[conformal_radius([abs(math.log(r['prediction'][j]/r['label'][j])) for r in select if r['prediction']]) for j in range(2)]
    return c

def probability(r,c): return float(np.interp(r['score'],c['x'],c['y'])) if c and c['x'] and r['prediction'] else None

def assess(rows,c):
    n=len(rows); valid=[r for r in rows if r['prediction']]; avg=lambda xs: float(st.mean(xs)) if xs else None
    accepted=[r for r in valid if c and c['threshold'] is not None and probability(r,c)>=c['threshold']]
    result={'n':n,'valid':len(valid),'joint_success':sum(correct(r) for r in rows)/n if n else None,'coverage':len(accepted)/n if n else None,'selective_risk':avg([not correct(r) for r in accepted]),'mean_seconds':avg([r.get('seconds',0) for r in rows]),'mean_calls':avg([r.get('model_calls',0) for r in rows]),'mean_tokens':avg([r.get('tokens',0) for r in rows]),'distinct_paths':len({tuple(r.get('actions',[])) for r in valid}),'brier':avg([(probability(r,c)-int(correct(r)))**2 for r in valid if probability(r,c) is not None])}
    for j,k in enumerate(['peak','duration']):
        result[k+'_mae']=avg([abs(r['prediction'][j]-r['label'][j]) for r in valid]); result[k+'_mape']=avg([abs(r['prediction'][j]-r['label'][j])/r['label'][j] for r in valid]); rad=c['radii'][j] if c else None; result[k+'_interval_coverage']=avg([abs(math.log(r['prediction'][j]/r['label'][j]))<=rad for r in valid]) if rad is not None else None
    return result

def gate(rows,best):
    m=assess(rows,None); called=[r for r in rows if r.get('model_calls',0)>0]; paths={tuple(a for a in r['actions'] if a in ('analog','trees','weather','finish')) for r in called if r['status']=='ok'}; frac=len(called)/len(rows); checks={'execution':m['valid']/len(rows)>=.95,'competitive_dev':m['joint_success']>=best-.05,'adaptive_paths':len(paths)>=2,'selective_calls':.15<=frac<=.8}; return {'pass':all(checks.values()),'checks':checks,'metrics':m,'called_fraction':frac,'llm_paths':len(paths),'best_deterministic':best}

def trial(e,tools,policy,threshold,model):
    t=time.monotonic(); llm=Ollama(model) if model!='deterministic' else None; r={'id':e['id'],'split':e['split'],'block':e['block'],'state':e['early']['state'],'availability':st.mean(e['early']['availability']),'warning_present':bool(e['early']['warning']),'label':e['label'],'policy':policy,'model':model}
    try:
        p,s,a=execute(e['early'],tools,policy,threshold,llm); r.update(prediction=p,score=s,actions=a,status='ok')
    except Exception as ex: r.update(prediction=None,score=None,actions=[],status='error',error=repr(ex))
    trace=llm.trace if llm else []; r.update(trace=trace,model_calls=len(trace),tokens=sum(x.get('prompt_tokens',0)+x.get('output_tokens',0) for x in trace),seconds=time.monotonic()-t); return r
