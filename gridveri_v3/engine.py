"""V3: cross-fitted numerical evidence fusion, separately trained acquisition utility.
No test outcomes or event metadata outside the explicitly whitelisted observation view enter a policy.
"""
import json, math, statistics as st, time, random, hashlib
import numpy as np
from sklearn.model_selection import GroupKFold
from sklearn.linear_model import Ridge
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.feature_extraction import DictVectorizer
from gridveri.agent import Ollama, ask_prediction, OUTPUT
from gridveri_v2.engine import Tools, bounded, choose_action, features

COST=.02
FIELDS=('peak','mean','trend','last','values','availability','warning','state','fips','start')
def clean(q,weather):
    v={k:q[k] for k in FIELDS};v['warning']=list(v['warning']) if weather else [];return v

def check_cohort(c,full=True):
    seen=set();splits=c['splits'];years={'train':2015,'development':2016,'calibration':2017,'test':2018};caps={'train':3500,'development':80,'calibration':160,'test':240}
    if set(splits)!=set(years):raise ValueError('Incorrect cohort partitions')
    for s,y in years.items():
        if full and len(splits[s])!=caps[s]:raise ValueError('Unexpected frozen cohort size')
        for e in splits[s]:
            if e['id'] in seen or e['split']!=s or int(e['early']['start'][:4])!=y:raise ValueError('Duplicate event or chronological partition violation')
            seen.add(e['id'])
            if full:
                q=e['early'];p,d=e['label'];v=q['values'];a=q['availability']
                if len(v)!=6 or len(a)!=6 or not all(math.isfinite(x) for x in v+a+[p,d]) or min(v)<=0 or min(a)<0 or max(a)>100 or not math.isclose(q['peak'],max(v)) or p<max(v)-1e-6 or d<6:raise ValueError('Invalid frozen cohort event')
    return True

def fold_splits(groups):
    n=min(4,len(set(groups)))
    if n<2:raise ValueError('Need >=2 training month blocks')
    return GroupKFold(n_splits=n).split(np.zeros(len(groups)),groups=groups)

def outcome(p,y):return int(all(abs(x-z)/z<=.25 for x,z in zip(p,y)))
def lower_bound(p,peak):
    if len(p)!=2 or not all(math.isfinite(float(x)) for x in p):raise ValueError('Invalid estimate')
    return [float(max(peak,p[0])),float(max(6,p[1]))]
def candidates(gains,cost=COST):return sorted([a for a,v in gains.items() if v>=cost])
def decide(llm,gains,allowed,base,context=None):
    # alphabetic list; not sorted by utility. Model may choose a non-greedy action or stop.
    prompt=json.dumps({'initial_estimate':base,'observations':context or {},'expected_joint_success_gain':{a:round(gains[a],4) for a in allowed},'allowed_actions':allowed+['finish'],'cost_per_extra_tool':COST},allow_nan=False)+'\nChoose one action to improve estimation after cost. analog retrieves past similar events; trees uses an independent tree estimator; weather uses archived warning overlap, not a causal attribution. finish means retain initial estimate. Return one action only. Never generate estimates.'
    return choose_action(llm,prompt,allowed+['finish'])

def encoded(pred,q):return [math.log(pred[0]/q['peak']),math.log(pred[1])]
def stack_vector(q,preds,subset):return [math.log1p(q['peak']),*(v/q['peak'] for v in q['values']),*(x for k in subset for x in encoded(preds[k],q))]
def router_features(q,base):
    # The warning contents are deliberately hidden from the controller in both arms.
    f=features(q,False);f.update(base_peak_ratio=math.log(base[0]/q['peak']),base_duration=math.log(base[1]));return f

class Learned:
    def __init__(self,train,weather):
        if not train or any(e['split']!='train' or not e['early']['start'].startswith('2015-') for e in train):raise ValueError('Only 2015 training events allowed')
        self.weather=weather;self.actions=['analog','trees']+(['weather'] if weather else []);self.kinds=['gb']+self.actions
        self.subsets={'base':['gb'],**{a:['gb',a] for a in self.actions},'all':self.kinds}
        # Reserve late training months for learning utility; no stack/base fitting on those labels.
        fit=[e for e in train if int(e['early']['start'][5:7])<=9];utility=[e for e in train if int(e['early']['start'][5:7])>9]
        if min(len(fit),len(utility))<100:raise ValueError('Insufficient separate 2015 fit/utility events')
        self.fit_ids={e['id'] for e in fit};self.utility_ids={e['id'] for e in utility}
        if self.fit_ids&self.utility_ids:raise ValueError('Training overlap')
        fitq=[clean(e['early'],weather) for e in fit]; oof=[None]*len(fit);fold_manifest=[]
        for j,(tr,te) in enumerate(fold_splits([e['block'] for e in fit]),1):
            print(f'V3 {"archive_weather" if weather else "primary"}: OOF fold {j}, fit {len(tr)}, predict {len(te)}',flush=True)
            t=Tools([fit[int(i)] for i in tr]);fold_manifest.append({'train_months':sorted({fit[int(i)]['block'] for i in tr}),'held_months':sorted({fit[int(i)]['block'] for i in te})})
            for i in te:oof[int(i)]={k:t.predict(fitq[int(i)],k,weather=weather) for k in self.kinds}
        self.tools=Tools(fit);self.stacks={};y=np.array([encoded(e['label'],q) for e,q in zip(fit,fitq)])
        for name,subset in self.subsets.items():
            if name=='base':continue
            X=np.array([stack_vector(q,p,subset) for q,p in zip(fitq,oof)]);self.stacks[name]=Ridge(alpha=10).fit(X,y)
        # Utility labels reflect actual improvements by the frozen numerical tools on disjoint training months.
        uqs=[clean(e['early'],weather) for e in utility]; up=[{k:self.tools.predict(q,k,weather=weather) for k in self.kinds} for q in uqs]
        self.vec=DictVectorizer(sparse=False);X=self.vec.fit_transform([router_features(q,p['gb']) for q,p in zip(uqs,up)])
        self.utility={};rates={}
        for a in self.subsets:
            ys=np.array([outcome(self.fuse(q,p,a),e['label']) for q,p,e in zip(uqs,up,utility)],dtype=float);rates[a]=float(ys.mean())
            self.utility[a]=HistGradientBoostingRegressor(max_iter=60,max_leaf_nodes=7,min_samples_leaf=35,l2_regularization=2,random_state=42).fit(X,ys)
        self.manifest={'base_fit_n':len(fit),'utility_fit_n':len(utility),'folds':fold_manifest,'utility_training_success':rates,'base_fit_ids_sha256':hashlib.sha256('\n'.join(sorted(self.fit_ids)).encode()).hexdigest(),'utility_fit_ids_sha256':hashlib.sha256('\n'.join(sorted(self.utility_ids)).encode()).hexdigest(),'weather':weather}
    def fuse(self,q,p,a):
        if a=='base':return p['gb']
        z=self.stacks[a].predict([stack_vector(q,p,self.subsets[a])])[0];z=np.clip(z,-30,30)
        return bounded([q['peak']*float(np.exp(z[0])),float(np.exp(z[1]))],q['peak'],self.tools.upper)
    def estimate_utility(self,q,base):
        X=self.vec.transform([router_features(q,base)])
        return {a:float(np.clip(m.predict(X)[0],0,1)) for a,m in self.utility.items()}
    def predict(self,q,policy,llm=None):
        q=clean(q,self.weather)
        if policy in ('persistence','analog','trees','weather','gb'):
            p=self.tools.predict(q,policy,weather=self.weather)
            return lower_bound(p,q['peak']),1.0,[policy],{'chosen':policy,'extra_tools':0,'tool_estimates':{policy:p}}
        if policy in ('direct_llm','rag_llm'):
            ctx={'first_six_observations':q['values'],'availability':q['availability'],'state':q['state']}; a=[]
            if policy=='rag_llm':ctx['historical_analog_estimate']=self.tools.predict(q,'analog',weather=self.weather);a=['analog']
            if self.weather:ctx['archived_warning_overlap']=q['warning']
            r=ask_prediction(llm,json.dumps(ctx)+'\n'+OUTPUT);p=bounded([r['peak'],r['duration']],q['peak'],self.tools.upper)
            return lower_bound(p,q['peak']),1-r['confidence'],a,{'chosen':policy,'extra_tools':len(a)}
        base=self.tools.predict(q,'gb');scores=self.estimate_utility(q,base);gains={a:scores[a]-scores['base'] for a in self.actions};allowed=candidates(gains);actions=['gb'];a='base';acquired={};ctx={'values':q['values'],'availability':q['availability'],'state':q['state']};status={ 'gains':gains,'eligible':allowed }
        def tool(k):
            if k not in acquired:acquired[k]=self.tools.predict(q,k,weather=self.weather);actions.append(k)
            return acquired[k]
        if policy=='full_stack':
            for k in self.actions:tool(k)
            pred=self.fuse(q,{'gb':base,**acquired},'all');score=1-scores['all'];a='all'
        elif policy in ['utility','agent','unguided','fixed_acquire']:
            if policy=='fixed_acquire':a=self.actions[0]
            elif policy=='utility' and allowed:a=max(allowed,key=lambda k:(gains[k],k))
            elif policy=='agent' and allowed:
                choice=decide(llm,gains,allowed,base,ctx);status['llm_action']=choice
                if choice!='finish':a=choice
            elif policy=='unguided' and allowed:
                # Same routing gate, same action set and budget; utility values withheld.
                choice=choose_action(llm,json.dumps({'observations':ctx,'estimate':base,'allowed':allowed+['finish']})+' Choose one evidence tool or finish. analog: similar cases; trees: independent estimate; weather: archived warning. Return one action only.',allowed+['finish']);status['llm_action']=choice
                if choice!='finish':a=choice
            if a!='base':tool(a)
            pred=self.fuse(q,{'gb':base,**acquired},a);score=1-scores[a]
        else:raise ValueError('Unknown policy')
        return lower_bound(pred,q['peak']),float(score),actions,{**status,'chosen':a,'tool_estimates':acquired,'base_estimate':base,'estimated_success':scores,'extra_tools':len(acquired)}

def trial(e,learned,policy,model,mode,llm_factory=Ollama):
    start=time.monotonic();llm=llm_factory(model) if model!='deterministic' else None
    q=e['early'];r={'id':e['id'],'split':e['split'],'block':e['block'],'state':q['state'],'fips':q['fips'],'availability':st.mean(q['availability']),'warning_present':bool(q['warning']),'label':e['label'],'policy':mode+'_'+policy,'model':model,'mode':mode,'method':policy}
    try:
        p,s,a,info=learned.predict(q,policy,llm);r.update(prediction=p,score=s,actions=a,details=info,status='ok')
    except Exception as ex:r.update(prediction=None,score=None,actions=[],details={},status='error',error=repr(ex))
    trace=llm.trace if llm else [];r.update(trace=trace,model_calls=len(trace),tokens=sum(x.get('prompt_tokens',0)+x.get('output_tokens',0) for x in trace),seconds=time.monotonic()-start);return r
