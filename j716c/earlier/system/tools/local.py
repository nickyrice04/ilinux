"""Offline, local stdio MCP client. Only named performance queries on pinned artifacts.
No network, private computer data, writable project mounts or persistent tool state.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

BASE = Path.home() / 'eyelinux/build/astra-lab'
INVENTORY = Path(__file__).resolve().parents[2]/'efficiency/metal/inventory.json'
TOOL = BASE/'craft-anything-cli'
INDEX = '9132eaf38fb3d261491d3e6c2a65ed144575531c328c0cbbc744010ea9397127'
PIN = '0c9eff46297fa526bb7c7b9cb959fceca47b8605a28128dac91dad4a4938f616'
ALLOWED = {'powerd','AppleT6050CLPC','thermalmonitord','AppleT6050PMGR',
           'ApplePMGR','AppleDCP','AppleMobileDispT605X-DCP','IOMobileGraphicsFamily-DCP',
           'IONVMeFamily','AGXMetalG17X','AGXG17X','AppleH16ANEInterface','aned','libmlx'}
METHODS = {'native_functions_decompile','native_function_callees_list',
           'native_function_callers_list','apple_macho_show','native_functions_list'}
LIMIT = 8 << 20

def require(ok, message):
    if not ok:
        raise ValueError(message)

def check(f, sha):
    require(f.resolve() == f and f.stat().st_size <= 128 << 20, 'invalid path or size')
    with f.open('rb') as reader:
        require(hashlib.file_digest(reader, 'sha256').hexdigest() == sha, 'pin drift')

def verify(tag):
    require(tag in ALLOWED, 'unknown image')
    check(TOOL, PIN)
    check(INVENTORY, INDEX)
    meta = json.loads(INVENTORY.read_bytes())['images'][tag+'.macho']
    path = BASE/(tag+'.macho')
    check(path, meta['sha256'])
    return path, meta

def make_argv(path):
    cmd = ['timeout','-k','2','15','taskset','-c','1','nice','-n','19',
           'prlimit','--as=536870912','--core=0','--cpu=10',f'--fsize={LIMIT}','--',
           'bwrap','--unshare-all','--die-with-parent','--new-session','--cap-drop','ALL',
           '--clearenv','--setenv','LD_LIBRARY_PATH','/lib','--setenv','HOME','/tmp',
           '--setenv','RAYON_NUM_THREADS','1','--setenv','PATH','/']
    for lib in ['ld-linux-aarch64.so.1','libc.so.6','libm.so.6','libgcc_s.so.1']:
        cmd += ['--ro-bind','/usr/lib/'+lib,'/lib/'+lib]
    return cmd+['--ro-bind',str(TOOL),'/craft','--ro-bind',str(path),'/input',
                '--dir','/tmp','--size',str(16<<20),'--tmpfs','/tmp','--proc','/proc',
                '--dev','/dev','--chdir','/tmp','--','/craft','mcp','--restricted',
                '--deep','--all-tools']

def encode(calls):
    env = dict(jsonrpc='2.0')
    req = [dict(**env,id=1,method='initialize',params={
        'protocolVersion':'2025-06-18','capabilities':{},
        'clientInfo':{'name':'eyelinux','version':'1'}}),
        dict(**env,method='notifications/initialized')]
    require(1 <= len(calls) <= 10 and all(k in METHODS for k,_ in calls),'unapproved request')
    for i,(k,args) in enumerate([('core_target_open',dict(path='/input')),*calls],2):
        req.append(dict(**env,id=i,method='tools/call',params=dict(name=k,arguments=args)))
    body = b''.join(json.dumps(r).encode()+b'\n' for r in req)
    require(len(body) < 32768, 'oversized request')
    return body

def decode(data, n, digest):
    require(0 < len(data) < LIMIT,'response size')
    replies = {}
    for row in data.splitlines():
        m = json.loads(row)
        i = m.get('id')
        if i is None:
            require(m.get('method') in ('notifications/message','notifications/progress'),'invalid event')
            continue
        require(type(i) is int and i not in replies and not m.get('error'),'protocol error')
        r = m['result']
        require(not r.get('isError'),'tool error')
        replies[i] = r
    require(set(replies) == set(range(1,n+3)),'incomplete')
    s = replies[1]['serverInfo']
    require((s['name'],s['version']) == ('craft-anything','0.7.0'),'unknown server')
    results = [replies[i]['structuredContent']['result'] for i in range(2,n+3)]
    require(results[0]['sha256'] == digest,'wrong target')
    return results[1:]

def run(tag,*calls):
    path,meta = verify(tag)
    # Unlinked regular file, never a shared-memory file. RLIMIT_FSIZE bounds even
    # unexpected tool output. The file is closed before returning or raising.
    with tempfile.TemporaryFile(dir=Path(__file__).resolve().parent) as out:
        proc = subprocess.run(make_argv(path), input=encode(calls), stdout=out,
                              stderr=subprocess.DEVNULL, timeout=20, close_fds=True,
                              env={'PATH':'/usr/bin','LC_ALL':'C'})
        require(proc.returncode == 0, f'sandbox error {proc.returncode}')
        out.seek(0)
        return decode(out.read(LIMIT),len(calls),meta['sha256'])

def names(tag):
    result, = run(tag,('native_functions_list',{'limit':5000}))
    require(len(result['functions']) == result['total'], 'incomplete function scan')
    return [f['name'] for f in result['functions'] if f.get('name') and f['name_source'] != 'synthetic']
