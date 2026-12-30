import os
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import pandas as pd, numpy as np, re, collections
D=os.environ.get('FW_DATA',ROOT+'/data/'); I=pd.read_pickle(D+'issues.pkl'); R=pd.read_pickle(D+'prs.pkl')
O=open(ROOT+'/results/extra.txt','w')
def P(*a):
    s=' '.join(map(str,a)); print(s); O.write(s+'\n')
I['dup_label']=I.labels.map(lambda l:any('duplicate' in x.lower() for x in l))
P('issues with duplicate label',int(I.dup_label.sum()),'| by reason'); P(I[I.dup_label].reason.value_counts().to_string())
P('labels top 25 among bot not_planned'); P(pd.Series([x for l in I[(I.actor!='human')&(I.reason=='not_planned')].labels for x in l]).value_counts().head(25).to_string())
I['report_like']=I.title.str.contains(r'(?i)report|digest|summary|status|daily|weekly|smoke|\[aw\]|failed',regex=True)
bot=I[I.actor!='human']
P('\nbot issues: expires x report_like x reason'); P(pd.crosstab([bot.expires,bot.report_like],bot.reason).to_string())
P('\nbot task issues (has PR) reason by engine'); P(pd.crosstab(bot[bot.has_pr].engine.fillna('none'),bot[bot.has_pr].reason).to_string())
# Copilot closed-unmerged PRs split by generating workflow of linked issue
link={}
for n,ps in zip(I.number,I.prs):
    for p in ps: link.setdefault(p,n)
gen=dict(zip(I.number,I.gen))
C=R[R.login=='Copilot'].copy(); C['src_issue']=C.number.map(link); C['src_gen']=C.src_issue.map(gen).fillna('no linked issue')
C['src_gen']=np.where(C.src_gen.str.startswith('wf:')|C.src_gen.str.startswith('bot:'),C.src_gen,np.where(C.src_gen=='human','human-filed issue',C.src_gen))
t=pd.crosstab(C.src_gen,C.status); t['n']=t.sum(1); t['unmerged%']=(100*t.closed_unmerged/t.n).round(2)
P('\nCopilot PRs by source issue generator (top 30)'); P(t.sort_values('n',ascending=False).head(30).to_string())
cu=C[C.status=='closed_unmerged']; P('\nCopilot closed-unmerged: zero-diff',int(cu.zero_diff.sum()),'WIP',int(cu.wip.sum()),'zero-diff OR WIP',int((cu.zero_diff.fillna(False)|cu.wip).sum()),'both',int((cu.zero_diff.fillna(False)&cu.wip).sum()))
P('Copilot PR monthly: n, unmerged%'); C['m']=C.created_at.str[:7]; g=C.groupby('m').agg(n=('number','size'),u=('status',lambda s:(s=='closed_unmerged').mean()*100)); P(g.round(2).to_string())
