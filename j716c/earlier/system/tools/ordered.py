"""One outstanding MCP method per step. Each session is private and bounded."""
from pathlib import Path
import json,os,select,subprocess,sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
import local as api
from local import require

def process_line(line,expected):
    m=json.loads(line)
    if 'id' not in m:
        require(m.get('method') in ('notifications/message','notifications/progress'),'invalid event')
        return False
    require(m['id']==expected and type(m['id']) is int and 'error' not in m,'reply id')
    require(not m['result'].get('isError'),'tool refused')
    return True

def collect(fd,received,expected,until):
    # Do not issue another request until the server has completed this one.
    read_from=len(received)
    scan=read_from
    while True:
        left=until-time.monotonic()
        require(left>0 and select.select([fd],[],[],left)[0],'response deadline')
        chunk=os.read(fd,min(65536,api.LIMIT-len(received)))
        require(chunk and len(received)+len(chunk)<api.LIMIT,'empty or oversized result')
        received.extend(chunk)
        while True:
            end=received.find(b'\n',scan)
            if end<0:
                scan=len(received)
                break
            if process_line(received[read_from:end],expected):
                require(end==len(received)-1,'unrequested data')
                return
            scan=read_from=end+1
def run(tag,*calls):
    path,meta=api.verify(tag)
    requests=api.encode(calls)
    end=time.monotonic()+18
    data=bytearray()
    with subprocess.Popen(api.make_argv(path),stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                   stderr=subprocess.DEVNULL,close_fds=True,env={'PATH':'/usr/bin','LC_ALL':'C'}) as proc:
        try:
            for line in requests.splitlines(keepends=True):
                ix=json.loads(line).get('id')
                proc.stdin.write(line)
                proc.stdin.flush()
                if ix is not None:collect(proc.stdout.fileno(),data,ix,end)
            proc.stdin.close()
            require(proc.wait(timeout=2)==0 and not proc.stdout.read(1),'sandbox completion')
        finally:
            if proc.poll() is None:proc.kill()
    return api.decode(data,len(calls),meta['sha256'])

def analyze(tag,keys):
    require(len(keys)<=9 and len(set(keys.values()))==len(keys),'analysis size')
    # One decompilation per function, followed by one graph query. Short
    # sessions keep the process memory and cumulative transport small.
    out={}
    for key,name in keys.items():
        d,c=run(tag,('native_functions_decompile',{'addresses':[name]}),
                ('native_function_callees_list',{'function':name}))
        require(d['succeeded']==1 and d['failed']==0,'bad decompilation')
        item,=d['items']
        require(item['input']==name and item['ok'] and item['entry']==c['entry'] and
                name==c['function'] and item['pseudo_code'],'inconsistent result')
        out[key]=(item['pseudo_code'],c['callees'],len(item['limitations']))
    return out
