"""Check only the structural evidence for scheduling and event delivery."""
import json
from pathlib import Path
import struct
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from local import run, verify, require

def direct_count(body, source, destination):
    # AArch64 BL, signed imm26 in instruction units relative to this instruction.
    require(len(body) % 4 == 0, 'unaligned text')
    hits=0
    for i,(w,) in enumerate(struct.iter_unpack('<I',body)):
        if w >> 26 == 0b100101:
            delta = ((w & 0x3ffffff) ^ (1<<25)) - (1<<25)
            hits += source + 4*(i+delta) == destination
    return hits

def body(data, entry, length):
    require(data[:8] == bytes.fromhex('cffaedfe0c000001'), 'arm64 image')
    n,sz = struct.unpack_from('<II',data,16)
    require(1 <= n <= 128 and 0 < sz <= len(data)-32,'header')
    pos = 32
    for _ in range(n):
        cmd,s = struct.unpack_from('<II',data,pos)
        require(s >= 8 and pos+s <= 32+sz,'load command')
        if cmd == 25 and s >= 72:
            name,vm,vs,off,fs = struct.unpack_from('<16sQQQQ',data,pos+8)
            if name.rstrip(b'\0') == b'__TEXT_EXEC':
                require(0 < length <= 4096 and 0 <= entry-vm <= min(vs,fs)-length and
                        off+fs <= len(data),'text bounds')
                idx = off+(entry-vm)
                return data[idx:idx+length]
        pos += s
    raise ValueError('text segment')

def analyze(tag, keys):
    d,*graphs=run(tag, ('native_functions_decompile',{'addresses':list(keys.values())}),
                  *(('native_function_callees_list',{'function':k}) for k in keys.values()))
    require(d['succeeded']==len(keys) and d['failed']==0 and len(d['items'])==len(keys),'decompilation')
    ans = {}
    for label,g in zip(keys,graphs,strict=True):
        name = keys[label]
        item, = [row for row in d['items'] if row['input']==name]
        require(item['ok'] and g['function']==name and item['entry']==g['entry'] and item['pseudo_code'],
                'lookup disagreement')
        ans[label] = (item['pseudo_code'],g['callees'],len(item['limitations']))
    return ans

def clpc():
    tag='AppleT6050CLPC'
    path,meta=verify(tag)
    idx, = run(tag, ('native_functions_list',{'limit':5000}))
    keys,entries={},{}
    for label,stem in [('send','sendPreferenceToScheduler'),('update','updateSchedulerPreference')]:
        f, = [f for f in idx['functions'] if stem in f['name'] and f['name_source']=='export']
        keys[label] = f['name']
        entries[label] = int(f['address'],0)
        if label=='update':
            length=f['size']
    require(all('ThreadGroupContainer' in key for key in keys.values()) and
            'CPUSchedPreference' in keys['send'] and 'ClusterMigrationPolicy' in keys['update'],'signature')
    info=analyze(tag,keys)
    calls=sum(c['name']==keys['send'] and not c['indirect'] for c in info['update'][1])
    independent=direct_count(body(path.read_bytes(),entries['update'],length),entries['update'],entries['send'])
    require(calls==1 and independent==1 and 'sendPreference' in info['update'][0], 'update→send')
    return dict(uuid=meta['image_uuid'],sha256=meta['sha256'],group_preference_parameters=True,
                update_calls_send=calls,bl_crosscheck=independent,
                paths={name:dict(calls=len(g),unnamed=sum(not c['name'] for c in g),
                                 limitations=lim) for name,(_,g,lim) in info.items()})

def timers(tag, key, extra):
    path,meta=verify(tag)
    pseudo,edges,lim=analyze(tag,{'init':key})['init']
    selected=['dispatch_source_create','dispatch_source_set_event_handler',
              'dispatch_source_set_timer','dispatch_resume','dispatch_time',*extra]
    imports = [c['name'] for c in edges if c['import'] and not c['indirect']]
    require(all('_'+k in imports and k in pseudo for k in selected),'mixed timer evidence')
    return dict(uuid=meta['image_uuid'],sha256=meta['sha256'],calls=len(edges),limitations=lim,
                matching_imports=selected)

def main():
    return {'craft':'0.7.0/stdio','scope':'static evidence only',
            'AppleT6050CLPC':clpc(),
            'powerd':timers('powerd','-[PMPowerModeHandler init]',
                            ['notify_register_dispatch','IOPSDrawingUnlimitedPower']),
            'thermalmonitord':timers('thermalmonitord','-[LifetimeServoController initWithParams:sensorList:]',[])}
if __name__=='__main__':
    print(json.dumps(main(),indent=2,sort_keys=True))
