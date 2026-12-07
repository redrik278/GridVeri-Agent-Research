"""Deterministic data plots based on recomputed archived metrics; no new inference."""
import csv,json,pathlib,numpy as np, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
P=pathlib.Path(__file__).parent; O=P/'figures';O.mkdir(exist_ok=True)
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'axes.labelsize':10,'xtick.labelsize':9,'ytick.labelsize':9,'pdf.fonttype':42,'svg.fonttype':'none'})
def read(v):return [r for r in csv.DictReader((P/'audit'/f'{v}_recomputed_metrics.csv').open()) if r['split']=='test']
def get(v,m,model=None):return next(r for r in read(v) if r['method']==m and (model is None or r['model']==model))
def save(fig,name):
 fig.savefig(O/(name+'.pdf'),bbox_inches='tight',pad_inches=.12);fig.savefig(O/(name+'.png'),dpi=600,bbox_inches='tight',pad_inches=.12);fig.savefig(O/(name+'.svg'),bbox_inches='tight',pad_inches=.12);plt.close(fig)
# 3 separate cohorts, do not treat as repeated performance on a fixed cohort.
labels=['V5.1 (n=96)','V6 (n=80)','V7 (n=32)']; selected=[(get('V51','logistic','deterministic'),get('V51','adaptive','qwen3:1.7b'),None),(get('V6','v51_logistic'),get('V6','v6_agent_only'),get('V6','v6_hybrid')),(get('V7','v6_logistic'),get('V7','v7_agent'),get('V7','v7_hybrid'))]
fig,ax=plt.subplots(figsize=(7.1,3.5),layout='constrained');x=np.arange(3)
for i,name in enumerate(['Conventional comparator','Standalone agent','Hybrid']):
 vals=[float(r[i]['balanced_accuracy'])*100 if r[i] else np.nan for r in selected];bars=ax.bar(x+(i-1)*.23,vals,.21,label=name);ax.bar_label(bars,labels=[f'{v:.1f}' if np.isfinite(v) else '' for v in vals],padding=3,fontsize=9)
ax.set_xticks(x,labels);ax.set_ylim(0,110);ax.set_ylabel('Balanced accuracy (%)');ax.legend(loc='upper center',ncol=3,fontsize=8,frameon=False);ax.set_axisbelow(True);ax.yaxis.grid(alpha=.2);save(fig,'Fig1_campaign_comparison')
order=[('v6_logistic','V6 logistic (V7 cohort)'),('v7_numeric_logistic','V7 numeric logistic'),('v7_text_logistic','V7 text + numeric logistic'),('v7_hybrid','V7 calibrated hybrid (weight = 0)'),('v6_hybrid','V6 fixed hybrid'),('keyword','Keyword rule'),('v7_static_no_nrc','Static 4B, no NRC'),('v7_static','Static 4B, with NRC'),('v7_agent','Verified standalone agent'),('v7_selective','Selective agent')]
fig,ax=plt.subplots(figsize=(7.1,4.3),layout='constrained');vals=[float(get('V7',m)['balanced_accuracy'])*100 for m,l in order];bars=ax.barh(np.arange(len(order)),vals);ax.set_yticks(np.arange(len(order)),[l for m,l in order]);ax.invert_yaxis();ax.bar_label(bars,fmt='%.2f',padding=4,fontsize=9);ax.set_xlim(0,103);ax.set_xlabel('Balanced accuracy (%)');ax.set_axisbelow(True);ax.xaxis.grid(alpha=.2);save(fig,'Fig2_V7_methods')
fig,ax=plt.subplots(figsize=(7.1,3.7),layout='constrained');ms=[('v6_logistic','Logistic'),('v7_static','Static 4B'),('v7_agent','Verified agent'),('v7_selective','Selective agent')];x=np.arange(len(ms));
for i,(k,l) in enumerate([('weather_recall','Weather recall'),('nonweather_recall','Non-weather recall'),('coverage','Coverage')]):
 vals=[float(get('V7',m)[k])*100 for m,n in ms];bars=ax.bar(x+(i-1)*.23,vals,.21,label=l);ax.bar_label(bars,fmt='%.1f',padding=3,fontsize=8)
ax.set_xticks(x,[l for m,l in ms]);ax.set_ylim(0,113);ax.set_ylabel('Percentage (%)');ax.legend(loc='upper center',ncol=3,fontsize=8,frameon=False);ax.yaxis.grid(alpha=.2);ax.set_axisbelow(True);save(fig,'Fig3_V7_recall_coverage')
r=json.loads((P/'audit/recomputed_audit.json').read_text())['human_review_by_answer_type'];fig,ax=plt.subplots(figsize=(7.1,2.5),layout='constrained');left=np.zeros(2);cats=['Confirm','Partly supported','Reject','Uncertain'];counts=np.array([[r[k].get(c,0) for c in cats] for k in ('definite','abstention')]);tot=counts.sum(axis=1)
for i,c in enumerate(cats):
 vals=counts[:,i]/tot*100;bars=ax.barh([0,1],vals,left=left,label=c,height=.5)
 for b,n,v in zip(bars,counts[:,i],vals):
  if v>10:ax.text(b.get_x()+v/2,b.get_y()+b.get_height()/2,f'{n} ({v:.1f}%)',ha='center',va='center',fontsize=9,color='white' if i==0 else 'black')
  elif n:ax.annotate(str(n),xy=(b.get_x()+v/2,b.get_y()+b.get_height()/2),xytext=(102,b.get_y()+b.get_height()/2),ha='left',va='center',fontsize=9,arrowprops={'arrowstyle':'-','lw':.6})
 left+=vals
ax.set_yticks([0,1],['Definite (n=73)','Abstention (n=55)']);ax.invert_yaxis();ax.set_xlim(0,110);ax.set_xticks(np.arange(0,101,20));ax.set_xlabel('Within-answer-type proportion (%)');ax.legend(loc='lower center',bbox_to_anchor=(.5,1),ncol=4,fontsize=8,frameon=False);save(fig,'Fig4_author_review')
