import json,glob,sys
want={(a.split('#')[0],int(a.split('#')[1])) for a in sys.argv[2:]}
lim=int(sys.argv[1]); seen=set()
for f in glob.glob('gh/*.json'):
    d=json.load(open(f)); items=d.get('items') if isinstance(d,dict) and 'items' in d else [d] if isinstance(d,dict) else d
    for i in items:
        k=(i['repository_url'].split('/')[-1],i['number'])
        if k in want and k not in seen:
            seen.add(k); print('=====',k,i['state'],i['title'],'comments',i['comments']); print((i['body'] or '')[:lim])
print('missing',want-seen)
