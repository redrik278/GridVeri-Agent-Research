"""Validate actual author export and calculate single-reviewer repeat agreement."""
import argparse,collections,json,pathlib
from extension import ROOT,sha,read,dump
DECISIONS={'Confirm','Partly supported','Reject','Uncertain'}
def audit(export,root=ROOT/'run'):
 p=root/'human_review_blinded.json';records=read(p);key=read(root/'human_review_key_PRIVATE.json');review=read(export);ids={r['review_id'] for r in records};j=review.get('judgments',{})
 if review.get('dataset_sha256')!=sha(p) or set(j)!=ids:raise ValueError('Review fingerprint or completeness check failed; do not impute missing ratings.')
 if any(not isinstance(r,dict) or r.get('decision') not in DECISIONS for r in j.values()):raise ValueError('Invalid judgment')
 if {r['review_id'] for r in key}!=ids:raise ValueError('Review key mismatch')
 repeats=[r for r in key if r['repeat_of']];original=[r for r in key if not r['repeat_of']];by_method={m:dict(collections.Counter(j[r['review_id']]['decision'] for r in original if r['method']==m)) for m in sorted({r['method'] for r in original})};agree=sum(j[r['review_id']]['decision']==j[r['repeat_of']]['decision'] for r in repeats)
 return {'review_type':'Single-author semantic assessment, not inter-rater reliability','n_judgments':len(j),'n_original':len(original),'n_repeats':len(repeats),'exact_repeat_agreement':agree/len(repeats) if repeats else None,'repeat_matches':agree,'by_method_original_only':by_method,'note':'No automatic labels; includes raw author judgments. Confirmation is contextual support, not incident attribution.'}
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('review',type=pathlib.Path);args=a.parse_args();result=audit(args.review);dump(ROOT/'run'/'AUTHOR_REVIEW_AUDIT.json',result);print(json.dumps(result,indent=2))
