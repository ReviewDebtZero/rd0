import os
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.makedirs(os.environ.get('FW_DATA',ROOT+'/data/'),exist_ok=True)
import json, os, sys, time, urllib.request
TOK=os.environ['GH_TOKEN']; OUT=os.environ.get('FW_DATA',ROOT+'/data/')+'issues_rest.jsonl'
f=open(OUT,'w'); url='https://api.github.com/repos/github/gh-aw/issues?state=all&per_page=100&sort=created&direction=asc'; n=0
KEEP=['number','title','body','state','state_reason','created_at','closed_at','user','labels','performed_via_github_app','pull_request','author_association','draft']
while url:
    for att in range(6):
        try:
            r=urllib.request.urlopen(urllib.request.Request(url,headers={'Authorization':'bearer '+TOK,'Accept':'application/vnd.github+json'}),timeout=120); data=json.load(r); break
        except Exception as e: print('retry',e,flush=True); time.sleep(15*(att+1))
    link=r.headers.get('Link','')
    for x in data:
        y={k:x.get(k) for k in KEEP}; y['user']={'login':x['user']['login'],'type':x['user']['type']} if x.get('user') else None
        y['labels']=[l['name'] for l in x.get('labels',[])]; y['performed_via_github_app']=(x.get('performed_via_github_app') or {}).get('slug')
        f.write(json.dumps(y)+'\n')
    f.flush(); n+=len(data); url=None
    for p in link.split(','):
        if 'rel="next"' in p: url=p[p.find('<')+1:p.find('>')]
    if n%5000<100: print(n,r.headers.get('X-RateLimit-Remaining'),flush=True)
print('done',n,time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),flush=True)
