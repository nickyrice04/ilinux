"""statustool.py apply|undo [BIN SRC RECEIPT]: let eyelinux-status describe the new controller. Works with either controller."""
import hashlib,json,os,sys
from pathlib import Path
H=Path(__file__).resolve().parent; P=Path('/home/omarchy/Projects/eyelinux/parity'); OLD='54bd50d8e5eff832ee3ca40a4d0f9ecff8b1ccede10266e93a173707e21f824b'
B,S,R=[Path(x) for x in sys.argv[2:5]] or [Path.home()/'.local/bin/eyelinux-status',P/'src/status.py',P/'reports/local/status.json']
KEEP=H/'saved/eyelinux-status.before'; sha=lambda b:hashlib.sha256(b).hexdigest()
EDITS=[("requested_MHz=x['request_khz']//1000,","requested_MHz=min(x['request_khz'],4608000)//1000,"),
 ("        if c.selection()=='adaptive' and int(c.AC.read_bytes()):\n","        if c.status().get('policy'):print('Clocks may use the range shown. Only heat near the profile limit lowers them.')\n        elif c.selection()=='adaptive' and int(c.AC.read_bytes()):\n"),
 ("state=x['state'],profile=x['profile'],\n","state=x['state'],profile=x['profile'],policy=x.get('policy'),heat_limit_C=h['config']['die_high_c'],\n"),
 ("        if result['cpu']!='adaptive' or result['timing']!='short' or result['single']!=3696:\n","        if not result['policy'] and (result['cpu']!='adaptive' or result['timing']!='short' or result['single']!=3696):\n"),
 ("        print(r['power'],' · ',r['cpu'],' · ',r['state'],' · ',r['timing'],'timing')\n","        print(r['power'],' · ',r['cpu'],' · ',r['state'],' · ',*(('power profile',r['policy']) if r['policy'] else (r['timing'],'timing')))\n"),
 ("        if r['power']=='AC'and r['cpu']=='adaptive' and r['timing']=='short':\n","""        if r['policy']:
            print('Clocks may use their full range up to the request above. Heat lowers them from about',str(r['heat_limit_C'])+' °C.')
            print('Normal fans follow Apple targets. Extra assistance starts at',str(r['assist_at_C'])+' °C.')
        elif r['power']=='AC'and r['cpu']=='adaptive' and r['timing']=='short':
""")]
def write(p,b):
    m=p.stat().st_mode&0o777; t=p.with_name(p.name+'.new'); t.write_bytes(b); os.chmod(t,m); os.replace(t,p)
def new(b):
    s=b.decode()
    for a,c in EDITS:
        if s.count(a)!=1: sys.exit('unexpected status tool, left alone')
        s=s.replace(a,c)
    compile(s,'status','exec'); return s.encode()
def receipt(h):
    x=json.loads(R.read_bytes()); x['bin/eyelinux-status']['sha256']=h; write(R,(json.dumps(x,indent=2)+'\n').encode())
cur=B.read_bytes(); act=sys.argv[1]
if act=='apply':
    if sha(cur)==OLD:
        n=new(cur); KEEP.parent.mkdir(exist_ok=True); KEEP.write_bytes(cur); write(B,n); receipt(sha(n))
        if sha(S.read_bytes())==OLD: write(S,n)
        print('status tool updated')
    elif KEEP.exists() and cur==new(KEEP.read_bytes()): print('status tool already updated')
    else: sys.exit('unexpected status tool, left alone')
elif act=='undo':
    if sha(cur)==OLD: print('status tool is the original')
    elif KEEP.exists() and cur==new(KEEP.read_bytes()):
        o=KEEP.read_bytes(); write(B,o); receipt(OLD)
        if S.read_bytes()==cur: write(S,o)
        print('status tool restored')
    else: sys.exit('unexpected status tool, left alone')
