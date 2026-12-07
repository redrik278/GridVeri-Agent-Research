import unittest, tempfile, csv, json
from pathlib import Path
from gridveri_v2.cohort import build
from gridveri_v2.engine import Tools, execute, trial, fit_calibration
from gridveri_v2.run import Journal, report, paired
from gridveri.data import COLS
from gridveri.core import summarize
class Integration(unittest.TestCase):
    def test_archive_partition_and_crossyear_exclusion(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); source=p/'source.csv'
            with source.open('w',newline='') as f:
                w=csv.DictWriter(f,fieldnames=COLS);w.writeheader()
                for y in range(2015,2023):
                    for h in range(6):w.writerow(dict(fips_code=1001,Hour=f'{y}-03-01T{h:02}:00:00+00:00',max_rolling_avg=h+2,state='AL',new_event_no=y,evDur_Hr=10,Max_outage=12,source_completeness_pct=90,Matched_Events='SV'))
            caps={s:1 for s in ('train','development','calibration','test')}; cohort=build(p/'new',source,caps)
            self.assertEqual([cohort['splits'][s][0]['early']['start'][:4] for s in caps],['2015','2016','2017','2018'])
            self.assertEqual(build(p/'new',source,caps),cohort)
    @staticmethod
    def case(i,split='train'):
        vals=[float(i+2+j) for j in range(6)]; q={**summarize(vals),'values':vals,'availability':[90]*6,'state':'AL','warning':['SV'],'start':'2015-03-01T00:00:00','fips':'01001'}
        return {'id':str(i),'split':split,'block':'2018-03','early':q,'label':[q['peak']*1.8,12+i%5]}
    def test_tool_fit_and_agent_only_selects_actions(self):
        tools=Tools([self.case(i) for i in range(60)]); e=self.case(20,'test'); q=e['early']
        class Stub:
            def __init__(self): self.a=iter(['analog','blend','finish'])
            def ask(self,prompt,schema=None):
                self.last=prompt; return {'action':next(self.a)}
        for policy in ('persistence','analog','gb','trees','weather','fixed_fusion','heuristic'):
            p,u,a=execute(q,tools,policy,0);self.assertGreaterEqual(p[0],q['peak']);self.assertGreaterEqual(p[1],6)
        pred,u,a=execute(q,tools,'agent',0,Stub()); self.assertIn('analog',a); self.assertGreater(pred[0],q['peak'])
        class NumericStub:
            def ask(self,prompt,schema=None):return {'peak':q['peak']*1.5,'duration':12,'early_peak':q['peak'],'early_mean':q['mean'],'confidence':.6}
        for policy in ('direct_llm','rag_llm'):
            pred,u,a=execute(q,tools,policy,0,NumericStub());self.assertGreater(pred[0],q['peak']);self.assertAlmostEqual(u,.4)
        with self.assertRaises(ValueError):Tools([e])
    def test_journal_resume_and_report(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); j=Journal(p/'journal.sqlite'); r={'id':'x','split':'test','model':'deterministic','policy':'gb','status':'ok','prediction':[10,10],'label':[10,10],'score':.2,'state':'AL','block':'2018-03','availability':90,'warning_present':True,'actions':['gb'],'seconds':.01,'model_calls':0}; j.save(r);j.close();j=Journal(p/'journal.sqlite');self.assertEqual(j.get({'id':'x','split':'test'},'deterministic','gb'),r);report(p,j.all(),{}, {'state':'test_fixture'});j.close();self.assertTrue((p/'joint_success.svg').exists());self.assertEqual(json.loads((p/'RUN_STATUS.json').read_text())['recorded'],1)
    def test_paired_requires_same_ids(self):
        self.assertIsNone(paired([{'id':'a'}],[{'id':'b'}]))
if __name__=='__main__':unittest.main()
