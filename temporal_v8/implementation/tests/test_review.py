"""Software-only reviewer export validation fixtures; not research judgments."""
import tempfile,pathlib,unittest
from extension import dump,sha
from audit_review import audit
class ReviewTests(unittest.TestCase):
 def test_incomplete_export_rejected_and_complete_repeat_audited(self):
  with tempfile.TemporaryDirectory() as t:
   p=pathlib.Path(t);dump(p/'human_review_blinded.json',[{'review_id':'one'},{'review_id':'two'}]);dump(p/'human_review_key_PRIVATE.json',[{'review_id':'one','method':'static','repeat_of':None},{'review_id':'two','method':'static','repeat_of':'one'}]);q=p/'review.json';data={'dataset_sha256':sha(p/'human_review_blinded.json'),'judgments':{'one':{'decision':'Confirm'}}};dump(q,data)
   with self.assertRaises(ValueError):audit(q,p)
   data['judgments']['two']={'decision':'Reject'};dump(q,data);r=audit(q,p);self.assertEqual(r['exact_repeat_agreement'],0);self.assertEqual(r['n_original'],1)
if __name__=='__main__':unittest.main()
