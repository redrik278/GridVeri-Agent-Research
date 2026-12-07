import unittest, math
from gridveri_v2.engine import bounded, combine, uncertainty, choose_action, route, fit_calibration, assess, gate
from gridveri_v2.cohort import year_split
class TestV2(unittest.TestCase):
    def test_new_temporal_holdout(self):
        self.assertEqual([year_split(x) for x in range(2015,2023)],['train','development','calibration','test',None,None,None,None])
    def test_peak_not_forced_to_persistence(self):
        self.assertEqual(bounded([40,20],10,[100,50]),[40,20])
    def test_bounds(self):
        self.assertEqual(bounded([200,100],120,[100,50]),[120,50])
        self.assertEqual(bounded([1,2],12,[100,50]),[12,6])
        with self.assertRaises(ValueError): bounded([float('nan'),8],12,[100,50])
    def test_blend(self):
        self.assertAlmostEqual(combine([10,10],[40,40])[0],20)
    def test_uncertainty_uses_disagreement(self):
        self.assertGreater(uncertainty([10,10],[100,100],100),uncertainty([10,10],[10,10],100))
    def test_route_varies_by_case(self):
        self.assertFalse(route(.1,.4)); self.assertTrue(route(.8,.4))
    def test_constrained_selection_retries(self):
        class Stub:
            def __init__(self): self.a=iter([{'action':'bad'},{'action':'analog'}])
            def ask(self,*a,**kw): return next(self.a)
        self.assertEqual(choose_action(Stub(),'test',['analog','finish']),'analog')
    def test_no_confident_predictions(self):
        rows=[{'prediction':[10,10],'label':[100,100],'score':i/100,'status':'ok'} for i in range(40)]
        c=fit_calibration(rows); self.assertIsNone(c['threshold']); self.assertEqual(assess(rows,c)['coverage'],0)
    def test_failed_predictions_count(self):
        r=[{'prediction':[10,10],'label':[10,10],'score':.1,'status':'ok'},{'prediction':None,'label':[10,10],'score':None,'status':'error'}]
        self.assertEqual(assess(r,None)['joint_success'],.5)
    def test_gate_detects_constant_tool_choices(self):
        rows=[{'prediction':[10,10],'label':[10,10],'score':.1,'status':'ok','actions':['analog','use'],'model_calls':1} for _ in range(20)]
        self.assertFalse(gate(rows,1)['pass'])
if __name__=='__main__': unittest.main()
