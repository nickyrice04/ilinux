"""Print a saved GitHub issue and its comments as text. Run with python3 -I."""
import json,sys,pathlib
d=pathlib.Path(sys.argv[1])
for n in sys.argv[2:]:
    i=json.loads((d/f'issue-{n}.json').read_text()); print(f"\n######## #{n} [{i['state']}] {i['title']} | {i['user']['login']} | {i['created_at']} upd {i['updated_at']} | {[l['name'] for l in i['labels']]}\n"); print(i['body'] or '')
    p=d/f'comments-{n}.json'
    for c in (json.loads(p.read_text()) if p.exists() else []): print(f"\n--- {c['user']['login']} {c['created_at']}\n{c['body']}")
