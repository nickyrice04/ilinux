# facts.py show | compare OLD.json : what the desktop looks and behaves like, in words, to compare before and after an update.
import json,re,subprocess as sp,sys,os
H=os.path.expanduser('~')
def out(*a):
    try: return sp.run(a,capture_output=True,text=True,timeout=8).stdout.strip()
    except Exception: return ''
def js(*a):
    try: return json.loads(out(*a))
    except ValueError: return None
MOD=((64,'Super'),(4,'Ctrl'),(8,'Alt'),(1,'Shift'))
def key(b):
    k=b.get('key') or f"code:{b.get('keycode')}"; m=b.get('modmask',0)
    return '+'.join([n for v,n in MOD if m&v]+[k.upper() if len(k)==1 else k])+(' (release)' if b.get('release') else '')+(f" [{b['submap']}]" if b.get('submap') else '')
def facts():
    f={}; binds={}
    for b in js('hyprctl','binds','-j') or []:
        d=b.get('description') or ('' if b.get('dispatcher')=='__lua' else f"{b.get('dispatcher')} {b.get('arg')}".strip())
        if d: binds.setdefault(key(b),set()).add(d)
    f['shortcuts']={k:sorted(v) for k,v in sorted(binds.items())}
    try: j=json.load(open(H+'/.config/omarchy/shell.json'))
    except (OSError,ValueError): j={}
    f['bar']=j.get('bar'); f['dock']=(j.get('dock') or {}).get('visibility')
    f['browser']=out('xdg-settings','get','default-web-browser')
    f['apps']={t:out('xdg-mime','query','default',t) for t in ('text/html','x-scheme-handler/https','application/pdf','image/png','image/jpeg','video/mp4','inode/directory','text/plain','audio/mpeg','application/zip')}
    m=[x for x in js('hyprctl','monitors','-j') or [] if x.get('name')=='eDP-1']
    f['screen']={k:(round(m[0][k]) if k=='refreshRate' else m[0].get(k)) for k in ('width','height','refreshRate','scale','reserved') if k in m[0]} if m else None
    l=js('hyprctl','layers','-j') or {}
    f['layers']=sorted({x['namespace'] for v in l.values() for w in v['levels'].values() for x in w if 'bar' in x['namespace'] or 'cutout' in x['namespace'] or 'strip' in x['namespace']})
    f['errors']=out('hyprctl','configerrors'); return f
if sys.argv[1]=='show': print(json.dumps(facts(),indent=1)); sys.exit()
a=json.load(open(sys.argv[2])); b=facts(); r=[]
for f in (a,b): f['shortcuts']={k:sorted({re.sub(r'^(HL\.Dispatcher\(\w+\)) \d+$',r'\1',d) for d in v}) for k,v in f['shortcuts'].items()}   # inner numbers differ at every start
if a['bar']!=b['bar']: r.append('bar: its contents or place changed')
if a['dock']!=b['dock']: r.append(f"dock: was {a['dock']}, is {b['dock']}")
if a['layers']!=b['layers']: r.append(f"camera strip or bar: was {', '.join(a['layers'])}, is {', '.join(b['layers'])}")
if a['screen'] and b['screen'] and a['screen']!=b['screen']: r.append(f"screen: was {a['screen']}, is {b['screen']}")
if a['browser']!=b['browser']: r.append(f"browser: was {a['browser']}, is {b['browser']}")
for t in a['apps']:
    if a['apps'][t]!=b['apps'].get(t): r.append(f"{t} opens in {b['apps'].get(t) or 'nothing'}, was {a['apps'][t]}")
x,y=a['shortcuts'],b['shortcuts']
for k in [k for k in x if 'code:0' in k and k not in y]:   # Hyprland before 0.57 names every number-row key "code:0"
    pre=k.split('code:0')[0]; got=[c for c in y if re.fullmatch(re.escape(pre)+r'code:[1-9]\d*',c)]; have={d for c in got for d in y[c]}
    lost=set(x[k])-have
    x.pop(k)
    x.update({c:y[c] for c in got})
    if lost: x[k]=sorted(lost)
if y: r+= [f"{k}: was \"{' / '.join(x[k])}\", is \"{' / '.join(y[k]) if k in y else 'nothing'}\"" for k in x if x[k]!=y.get(k)]
if b['errors'] and b['errors']!=a['errors']: r.append('settings with errors: '+b['errors'][:200])
new=[k for k in y if k not in x]
print('same as before' if not r else f'{len(r)} things differ'); print(*r,sep='\n',end='\n' if r else '')
if new: print(f"new shortcuts: {len(new)}")
