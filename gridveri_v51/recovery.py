"""Immutable migration of the exact stopped V5.0 development campaign."""
import json, pathlib, shutil, sqlite3
from .data import digest
EXPECTED={'trials.jsonl':'b8e05dc329bc2bee085d52515144c9888151c0d297e84cb7666b2be3cbe68d0a','run_config.json':'9a7e23bedde7f4009a9dfe6f6563f88f2f88505910b30955755f620b8a11185a','cohort.json':'3ff8cfcbb9467158b5bfb26c40c8cd0ae735bb7eedeec1f6ea3f86bc100d3636','sources.json':'7c591b7f37ce8f4417b8c5f904a1bd9d1fd48e2c3256e48f90714456ddf588b3'}
def copy_atomic(src,dst):
 tmp=dst.with_suffix(dst.suffix+'.tmp');shutil.copyfile(src,tmp);tmp.replace(dst)

def snapshot(root,out):
 original=root/'results_v5';archive=out/'original_v5';archive.mkdir(exist_ok=True)
 for n,h in EXPECTED.items():
  src=original/n
  if digest(src)!=h:raise RuntimeError('Original file differs from uploaded stopped run: '+n)
  dst=archive/n
  if dst.exists() and digest(dst)!=h:raise RuntimeError('Original snapshot changed: '+n)
  if not dst.exists():copy_atomic(src,dst)
 for n in ('cohort.json','sources.json','benchmark_audit.json','candidate_contexts.json','evidence_2019.json','evidence_2020.json','evidence_2021.json','evidence_2022.json'):
  src=original/n;dst=out/n
  if dst.exists() and digest(dst)!=digest(src):raise RuntimeError('Frozen input differs: '+n)
  if not dst.exists():copy_atomic(src,dst)
 for n in ('metrics.csv','DEVELOPMENT_GATES.json','RUN_STATUS.json','REPORT.md'):
  dst=archive/n
  if not dst.exists():shutil.copyfile(original/n,dst)
 cfg=json.loads((archive/'run_config.json').read_text())
 for n,h in cfg['code'].items():
  src=root/'gridveri_v5'/n
  if digest(src)!=h:raise RuntimeError('Original code differs: '+n)
  dst=archive/'source_code'/n;dst.parent.mkdir(exist_ok=True)
  if not dst.exists():copy_atomic(src,dst)
  elif digest(dst)!=h:raise RuntimeError('Archived code differs: '+n)
 rows=[json.loads(l) for l in (archive/'trials.jsonl').read_text().splitlines()]
 validate(rows,json.loads((out/'cohort.json').read_text()),cfg)
 return rows,cfg

def validate(rows,cases,cfg):
 dev={c['id']:c for c in cases if c['split']=='development'};plans=[('deterministic',m) for m in cfg['methods'][:4]]+[(mo,m) for mo in cfg['models'] for m in cfg['methods'][4:]]
 expected={(mo,m,i) for mo,m in plans for i in dev};actual={(r['model'],r['method'],r['id']) for r in rows}
 if len(rows)!=960 or len(actual)!=len(rows) or expected!=actual:raise RuntimeError('Original trial keys mismatch')
 for r in rows:
  c=dev[r['id']]
  if r['split']!='development' or r['gold']!=c['gold'] or r['date']!=c['date']:raise RuntimeError('Original reference mismatch')
  if r['status'] not in ('ok','error') or (r['status']=='error' and not r['error'].startswith('JSONDecodeError')):raise RuntimeError('Unexpected original failure')
 if sum(r['status']=='error' for r in rows)!=47:raise RuntimeError('Expected 47 original JSON errors')

def seed(db,rows):
 # One transaction: preserve successful observations; never overwrite a repaired row on resume.
 with db:
  for r in rows:
   if r['status']=='ok':
    x={**r,'origin':'v5.0_first_pass_success','logical_llm_calls':r.get('llm_calls',0)}
    db.execute('INSERT OR IGNORE INTO trials VALUES (?,?,?,?,?)',(r['split'],r['model'],r['method'],r['id'],json.dumps(x,allow_nan=False)))
