import os
import pandas as pd, numpy as np, re, os
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.model_selection import GroupKFold
from sklearn.metrics import roc_auc_score
D=os.environ.get('AIDEV_DATA','data/')
pr=pd.read_parquet(D+'pull_request.parquet',columns=['id','title','body','agent','state','merged_at','repo_id'])
s=pd.read_parquet(os.environ.get('WORK','work/')+'per_pr_signals.parquet')
d=pr.merge(s,left_on='id',right_on='pr_id')
d=d[(d.state=='closed')&(d.nopatch_rows==0)&(d.files_rows>0)].copy()
d['merged']=d.merged_at.notna().astype(int)
# human review outcome
rv=pd.read_parquet(D+'pr_reviews.parquet',columns=['pr_id','user_type','state'])
rv=rv[rv.user_type=='User']
cr=set(rv.loc[rv.state=='CHANGES_REQUESTED','pr_id'])
rc=pd.read_parquet(D+'pr_review_comments.parquet',columns=['pull_request_url','user_type'])
rc=rc[rc.user_type=='User']
# map url -> pr id via html_url number
full=pd.read_parquet(D+'pull_request.parquet',columns=['id','html_url'])
full['api']=full.html_url.str.replace('https://github.com/','https://api.github.com/repos/',regex=False).str.replace('/pull/','/pulls/',regex=False)
rcn=rc.merge(full[['id','api']],left_on='pull_request_url',right_on='api').groupby('id').size()
d['human_inline']=d.id.map(rcn).fillna(0)
d['rework']=((d.human_inline>0)|d.id.isin(cr)).astype(int)
# files
pf=pd.read_parquet(os.environ.get('WORK','work/')+'pr_files.parquet')
pf=pf[pf.pr_id.isin(d.id)]
pf['stem']=pf.filename.str.split('/').str[-1].str.rsplit('.',n=1).str[0].str.lower()
nf=pf.groupby('pr_id').size(); d['n_files']=d.id.map(nf).fillna(0)
d['n_dirs']=d.id.map(pf.assign(dd=pf.filename.str.rsplit('/',n=1).str[0]).groupby('pr_id').dd.nunique()).fillna(0)
body=(d.title.fillna('')+' '+d.body.fillna('')).str.lower(); bmap=dict(zip(d.id,body))
def frac(g,txt):
    st=[x for x in g if isinstance(x,str) and len(x)>=3]
    return np.nan if not st else np.mean([x in txt for x in st])

pm={k:frac(list(g.stem),bmap.get(k,'')) for k,g in pf.groupby('pr_id')}
d['plan_match']=d.id.map(pm)
# issue
ri=pd.read_parquet(D+'related_issue.parquet'); iss=pd.read_parquet(D+'issue.parquet',columns=['id','title','body'])
ri=ri.merge(iss,left_on='issue_id',right_on='id',suffixes=('','_i'))
itxt=(ri.title.fillna('')+' '+ri.body.fillna('')).groupby(ri.pr_id).apply(' '.join).str.lower()
d['has_issue']=d.id.isin(itxt.index).astype(int)
it=d.id.map(itxt).fillna('')
d['issue_len']=np.log1p(it.str.len())
d['issue_struct']=it.str.count(r'expected|actual|steps to reproduce|repro|traceback|error|```|acceptance|should ')
im={k:frac(list(g.stem),itxt.get(k,'')) for k,g in pf[pf.pr_id.isin(itxt.index)].groupby('pr_id')}
d['scope_reach']=d.id.map(im)  # Fence-like: share of changed files named in issue
d['body_len']=np.log1p(d.body.fillna('').str.len())
d['size']=np.log1p(d['add']+d['del']); d['lfiles']=np.log1p(d.n_files); d['ldirs']=np.log1p(d.n_dirs)
d['has_test']=(d.test_rows>0).astype(int); d['noassert']=(d.py_fn_noassert>0).astype(int) if 'py_fn_noassert' in d else 0
d['skip']=(d.skip_added>0).astype(int); d['aloss']=((d.assert_removed>d.assert_added)&(d.test_rows>0)).astype(int)
d['ci_loose']=((d.ci_loosen_add>0)|(d.ci_test_line_removed>0)).astype(int); d['test_del']=(d.test_file_removed>0).astype(int)
for c in ['plan_match','scope_reach']:
    d[c+'_na']=d[c].isna().astype(int); d[c]=d[c].fillna(0)
ag=pd.get_dummies(d.agent,prefix='ag',dtype=int); d=pd.concat([d,ag],axis=1)
SIZE=['size','lfiles','ldirs']; AG=list(ag.columns)
PARTS=['plan_match','plan_match_na','body_len','has_issue','issue_len','issue_struct','scope_reach','scope_reach_na','has_test','noassert','skip','aloss','ci_loose','test_del']
models={'size':SIZE,'size+agent':SIZE+AG,'parts_only':PARTS,'size+agent+parts':SIZE+AG+PARTS,'size+agent+issue_len':SIZE+AG+['has_issue','issue_len'],'size+agent+scope':SIZE+AG+['scope_reach','scope_reach_na','has_issue']}
rng=np.random.default_rng(0)
import sys
def run(y,sub,name):
    X=d.loc[sub]; yy=X[y].values; g=X.repo_id.values; preds={}
    for m,cols in models.items():
        p=np.zeros(len(X))
        for tr,te in GroupKFold(5).split(X,yy,g):
            clf=make_pipeline(StandardScaler(),LogisticRegression(max_iter=2000)).fit(X[cols].values[tr],yy[tr]); p[te]=clf.predict_proba(X[cols].values[te])[:,1]
        preds[m]=p
    repos=np.unique(g); idx={r:np.where(g==r)[0] for r in repos}
    print(f'\n== {name}: outcome={y} n={len(X)} pos_rate={yy.mean():.4f} repos={len(repos)}')
    B=[]
    for b in range(300):
        rs=rng.choice(repos,len(repos)); ii=np.concatenate([idx[r] for r in rs])
        if yy[ii].min()==yy[ii].max(): continue
        B.append({m:roc_auc_score(yy[ii],preds[m][ii]) for m in models})
    B=pd.DataFrame(B)
    for m in models:
        a=roc_auc_score(yy,preds[m]); dlt=B[m]-B['size']
        print(f'{m:26s} AUROC={a:.4f} CI95=[{B[m].quantile(.025):.4f},{B[m].quantile(.975):.4f}]  delta_vs_size={a-roc_auc_score(yy,preds["size"]):+.4f} CI95=[{dlt.quantile(.025):+.4f},{dlt.quantile(.975):+.4f}]  delta_vs_size+agent={a-roc_auc_score(yy,preds["size+agent"]):+.4f} CI95=[{(B[m]-B["size+agent"]).quantile(.025):+.4f},{(B[m]-B["size+agent"]).quantile(.975):+.4f}]')

# ---- outcome: revert or follow-up fix (within AIDev only)
allpr=pd.read_parquet(D+'pull_request.parquet',columns=['id','number','title','body','repo_id','created_at','merged_at'])
allpr['created']=pd.to_datetime(allpr.created_at,utc=True); allpr['mergedt']=pd.to_datetime(allpr.merged_at,utc=True)
cm=pd.read_parquet(D+'pr_commits.parquet',columns=['sha','pr_id','message'])
rv=cm.message.fillna('').str.extract(r'This reverts commit ([0-9a-f]{7,40})')[0].dropna()
sha2pr=dict(zip(cm.sha,cm.pr_id)); rev_src=dict(zip(cm.loc[rv.index,'pr_id'],rv))
reverted=set()
for src,sh in zip(cm.loc[rv.index,'pr_id'],rv):
    t=sha2pr.get(sh) or next((v for k,v in sha2pr.items() if k.startswith(sh)),None) if len(sh)<40 else sha2pr.get(sh)
    if t is not None and t!=src: reverted.add(t)
n_commit_rev=len(reverted)
# title-based reverts: 'Revert "<title>"'
rt=allpr[allpr.title.str.match(r'(?i)^\s*revert',na=False)]
key={(r,t.strip().lower()):i for i,r,t in zip(allpr.id,allpr.repo_id,allpr.title.fillna(''))}
import re as _re
for r,t,b in zip(rt.repo_id,rt.title.fillna(''),rt.body.fillna('')):
    m=_re.match(r'(?i)^\s*revert\s*"(.+)"',t)
    if m and (r,m.group(1).strip().lower()) in key: reverted.add(key[(r,m.group(1).strip().lower())])
    for num in _re.findall(r'(?i)reverts?\s+(?:[\w./-]+)?#(\d+)',b):
        q=allpr[(allpr.repo_id==r)&(allpr.number==int(num))]
        reverted.update(q.id.tolist())
# follow-up fix: later PR in same repo, created within 30 days after merge, title/body references #number and fix words
fx=allpr[(allpr.title.fillna('')+' '+allpr.body.fillna('')).str.contains(r'(?i)\b(fix|bug|regression|broke|revert|hotfix)',regex=True)]
refs=[]
for i,r,c,txt in zip(fx.id,fx.repo_id,fx.created,(fx.title.fillna('')+' '+fx.body.fillna(''))):
    for num in set(_re.findall(r'(?<![\w/])#(\d{1,6})\b',txt)): refs.append((r,int(num),c,i))
rf=pd.DataFrame(refs,columns=['repo_id','number','fix_created','fix_id'])
j=rf.merge(allpr[['id','repo_id','number','mergedt']],on=['repo_id','number'])
j=j[(j.fix_id!=j.id)&j.mergedt.notna()&(j.fix_created>j.mergedt)&(j.fix_created<=j.mergedt+pd.Timedelta(days=30))]
followup=set(j.id)
print('reverted (commit msg)',n_commit_rev,'reverted total',len(reverted),'followup fix',len(followup))
d['reverted']=d.id.isin(reverted).astype(int); d['followup']=d.id.isin(followup).astype(int); d['bad_after']=((d.reverted+d.followup)>0).astype(int)
mg=d.index[d.merged==1]
print('merged PRs in sample',len(mg),'reverted',int(d.loc[mg,'reverted'].sum()),'followup',int(d.loc[mg,'followup'].sum()),'either',int(d.loc[mg,'bad_after'].sum()))
d['ci_only']=d.ci_loose; 
models['size+parts']=SIZE+PARTS
models['size+ci_loose']=SIZE+['ci_loose']
models['size+test_signals']=SIZE+['has_test','noassert','skip','aloss','test_del']
run('bad_after',mg,'merged PRs: revert or follow-up fix within 30d')
run('reverted',mg,'merged PRs: revert only')
