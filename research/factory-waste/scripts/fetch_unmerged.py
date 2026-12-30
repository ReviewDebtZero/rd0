import os
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.makedirs(os.environ.get('FW_DATA',ROOT+'/data/'),exist_ok=True)
import json, os, sys, time, urllib.request, datetime as dt
TOK=os.environ['GH_TOKEN']; OUT=open(os.environ.get('FW_DATA',ROOT+'/data/')+'unmerged_prs.jsonl','w')
Q="""query($q:String!,$c:String){search(query:$q,type:ISSUE,first:100,after:$c){issueCount pageInfo{hasNextPage endCursor} nodes{... on PullRequest{number createdAt closedAt isDraft additions deletions changedFiles title author{login} closingIssuesReferences(first:5){nodes{number}} reviews(first:1){totalCount} commits{totalCount}}}} rateLimit{remaining}}"""
d=dt.date(2025,8,12); end=dt.date(2026,12,7); n=0
while d<end:
    q=f"repo:github/gh-aw is:pr is:closed is:unmerged created:{d.isoformat()}"
    cur=None
    while True:
        for att in range(6):
            try:
                r=json.load(urllib.request.urlopen(urllib.request.Request('https://api.github.com/graphql',data=json.dumps({'query':Q,'variables':{'q':q,'c':cur}}).encode(),headers={'Authorization':'bearer '+TOK}),timeout=120))
                if 'errors' in r: raise Exception(str(r['errors'])[:200])
                break
            except Exception as e: print('retry',d,e,flush=True); time.sleep(20*(att+1))
        s=r['data']['search']
        if s['issueCount']>1000: print('WARN >1000',d,flush=True)
        for x in s['nodes']: OUT.write(json.dumps(x)+'\n')
        OUT.flush(); n+=len(s['nodes'])
        if not s['pageInfo']['hasNextPage']: break
        cur=s['pageInfo']['endCursor']
    d+=dt.timedelta(days=1)
    if d.day==1: print(d,n,r['data']['rateLimit'],flush=True)
print('done',n,time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),flush=True)
