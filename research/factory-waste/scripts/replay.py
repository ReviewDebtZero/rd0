import os
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import re, sys, collections, subprocess, datetime as dt, json
import numpy as np, pandas as pd
from rd0_jinx.text import tokens
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import roc_auc_score
from difflib import SequenceMatcher
D=os.environ.get('FW_DATA',ROOT+'/data/'); OUT=open(ROOT+'/results/replay.txt','w')
def P(*a):
    s=' '.join(str(x) for x in a); print(s,flush=True); OUT.write(s+'\n'); OUT.flush()
I=pd.read_pickle(D+'issues.pkl').sort_values('created_at').reset_index(drop=True)
R=pd.read_pickle(D+'prs.pkl')
I['ct']=pd.to_datetime(I.created_at,utc=True); I['cl']=pd.to_datetime(I.closed_at,utc=True)
def strip(b):
    b=re.sub(r'<!--.*?-->','',b,flags=re.S); b=re.sub(r'(?m)^>.*$','',b); return b
I['txt']=(I.title+'\n'+I.body.map(strip))
vec=TfidfVectorizer(tokenizer=tokens,lowercase=False,token_pattern=None,sublinear_tf=True,min_df=2)
X=vec.fit_transform(I.txt)
# candidate window: earlier issues open at creation time or closed within 30 days before, created within 90 days
ct=I.ct.values; cl=I.cl.values; n=len(I)
best_cos=np.zeros(n); best_j=-np.ones(n,int); title_exact=np.zeros(n,bool); lev90=np.zeros(n,bool)
nt=I.nt.values; byt=collections.defaultdict(list)
for i in range(n):
    t=ct[i]; lo=np.searchsorted(ct,t-np.timedelta64(90,'D'))
    cand=np.arange(lo,i)
    if len(cand):
        ok=np.isnat(cl[cand])|(cl[cand]>t-np.timedelta64(30,'D'))
        cand=cand[ok]
    if len(cand):
        s=(X[cand]@X[i].T).toarray().ravel(); k=s.argmax(); best_cos[i]=s[k]; best_j[i]=cand[k]
        cs=set(cand.tolist())
        if len(nt[i])>=8 and any(j in cs for j in byt[nt[i]]): title_exact[i]=True
        # Levenshtein-like ratio on titles for top-20 by cosine
        top=cand[np.argsort(-s)[:20]]
        lev90[i]=any(SequenceMatcher(None,nt[i],nt[j]).ratio()>=0.9 for j in top) if len(nt[i])>=8 else False
    byt[nt[i]].append(i)
    if i%10000==0: P('progress',i,n)
I['jinx_cos']=best_cos; I['title_exact']=title_exact; I['title_lev90']=lev90
# prior failure: best match (cos>=0.5 or exact title) is an issue whose PRs all closed unmerged, or a closed-unmerged Copilot PR with same nt before creation
pu=I.pr_unmerged_only.values
cop=R[(R.login=='Copilot')&(R.status=='closed_unmerged')]
cpt=collections.defaultdict(list)
for t,c in zip(cop.nt,pd.to_datetime(cop.closed_at,utc=True)): cpt[t].append(c)
I['prior_fail']=[(best_j[i]>=0 and best_cos[i]>=0.5 and pu[best_j[i]]) or (len(nt[i])>=8 and any(c<I.ct[i] for c in cpt.get(nt[i],[]))) for i in range(n)]
# grounding: file paths named in issue must exist at last commit before creation
PATH=re.compile(r'(?<![\w/.-])((?:\.github|pkg|cmd|actions|docs|scripts|internal|specs|schemas|skills)/[\w./-]+\.\w{1,5})\b')
I['paths']=I.body.map(lambda b:sorted(set(PATH.findall(strip(b)))))
G=os.environ.get('GH_AW_CLONE','gh-aw'); cache={}
def tree(day):
    if day in cache: return cache[day]
    sha=subprocess.run(['git','-C',G,'rev-list','-1',f'--before={day}T23:59:59Z','main'],capture_output=True,text=True).stdout.strip()
    fs=set(subprocess.run(['git','-C',G,'ls-tree','-r','--name-only',sha],capture_output=True,text=True).stdout.split('\n')) if sha else set()
    cache[day]=fs; return fs
miss=[]
for i,(ps,c) in enumerate(zip(I.paths,I.ct)):
    if not ps: miss.append(np.nan); continue
    fs=tree((c-pd.Timedelta(days=1)).strftime('%Y-%m-%d')) | tree(c.strftime('%Y-%m-%d'))
    miss.append(sum(p not in fs for p in ps)/len(ps))
I['path_missing']=miss; I['ungrounded']=I.path_missing>=0.5
I['body_len']=I.body.str.len()
I.drop(columns=['txt']).to_pickle(D+'issues_replay.pkl')
def evaluate(sub,name):
    lab=sub[sub.reason.isin(['not_planned','duplicate','completed'])].copy(); y=lab.reason.isin(['not_planned','duplicate']).astype(int)
    P(f'\n== {name}: labelled n={len(lab)} waste(not_planned+duplicate)={int(y.sum())} ({100*y.mean():.2f}%) duplicate={int((lab.reason=="duplicate").sum())}')
    def pr(flag,nm):
        f=flag.values.astype(bool); tp=int((f&(y.values==1)).sum()); fp=int((f&(y.values==0)).sum())
        P(f'{nm:34s} flagged={int(f.sum()):6d} precision={tp/max(1,tp+fp):.4f} recall={tp/max(1,int(y.sum())):.4f}')
    pr(lab.title_exact,'title exact (normalized)'); pr(lab.title_lev90,'title ratio>=0.9')
    for th in [0.5,0.6,0.7,0.8,0.9]: pr(lab.jinx_cos>=th,f'jinx-issue cosine>={th}')
    pr(lab.prior_fail,'prior-failure link'); pr(lab.ungrounded.fillna(False),'ungrounded paths (>=50% missing)')
    pr((lab.jinx_cos>=0.7)|lab.prior_fail|lab.ungrounded.fillna(False),'any(jinx>=0.7, prior_fail, ungrounded)')
    pr(lab.body_len<lab.body_len.quantile(0.2),'baseline: shortest 20% body')
    rng=np.random.default_rng(0)
    for col,sg in [('body_len',-1),('jinx_cos',1)]:
        s=sg*lab[col].values; a=roc_auc_score(y,s); B=[]
        for b in range(300):
            ii=rng.integers(0,len(lab),len(lab)); 
            if y.values[ii].min()!=y.values[ii].max(): B.append(roc_auc_score(y.values[ii],s[ii]))
        P(f'AUROC {col}{" (shorter=waste)" if sg<0 else ""} = {a:.4f} CI95=[{np.quantile(B,.025):.4f},{np.quantile(B,.975):.4f}]')
bot=I[I.actor!='human']
evaluate(bot,'bot/workflow-filed issues')
evaluate(bot[bot.has_pr],'bot-filed task issues (linked to >=1 PR)')
evaluate(bot[~bot.expires],'bot-filed issues without expires marker')
# before/after PR #32655 (merged 2026-05-16T19:35:29Z): same run + same normalized title duplicates
cut=pd.Timestamp('2026-05-16T19:35:29Z')
b=bot[bot.run.notna()&(bot.nt.str.len()>=8)]
g=b.groupby(['run','nt']).size()
dup=b.set_index(['run','nt']).index.map(lambda k:g[k]>1)
b=b.assign(within_run_dup=np.array(dup))
for nm,s in [('before',b[b.ct<cut]),('after',b[b.ct>=cut])]:
    s2=bot[(bot.ct<cut) if nm=='before' else (bot.ct>=cut)]
    P(f'{nm} #32655: bot issues={len(s2)} with run id={len(s)} within-run same-title dup issues={int(s.within_run_dup.sum())} ({100*s.within_run_dup.mean():.3f}%) | cross-run title-exact={int(s2.title_exact.sum())} ({100*s2.title_exact.mean():.2f}%) | duplicate-closed={int((s2.reason=="duplicate").sum())} | jinx>=0.7 {100*(s2.jinx_cos>=0.7).mean():.2f}%')
# 30-day windows around cutoff
for nm,lo,hi in [('30d before',cut-pd.Timedelta(days=30),cut),('30d after',cut,cut+pd.Timedelta(days=30))]:
    s=b[(b.ct>=lo)&(b.ct<hi)]; s2=bot[(bot.ct>=lo)&(bot.ct<hi)]
    P(f'{nm}: bot issues={len(s2)} within-run dup={int(s.within_run_dup.sum())} ({100*s.within_run_dup.mean():.3f}%) cross-run title-exact {100*s2.title_exact.mean():.2f}%')
# sample for human labelling: 200 stratified flagged/unflagged
lab=bot[bot.reason.isin(['not_planned','duplicate','completed'])]
fl=lab[(lab.jinx_cos>=0.7)|lab.prior_fail|lab.ungrounded.fillna(False)]
samp=pd.concat([fl.sample(min(150,len(fl)),random_state=0),lab.drop(fl.index).sample(50,random_state=0)])
LS=ROOT+'/labels/label_sample_200.csv'
if os.path.exists(LS): P('label sample exists, not overwritten:',LS)
else:
    samp[['number','title','gen','reason','jinx_cos','prior_fail','ungrounded']].assign(url=lambda x:'https://github.com/github/gh-aw/issues/'+x.number.astype(str)).to_csv(LS,index=False)
    P('label sample written',len(samp))
