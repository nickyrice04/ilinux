"""Read only. No cursor data, input events, device nodes, profiles or writes."""
import json
from pathlib import Path
import subprocess as sp

def need(ok, why):
    if not ok: raise ValueError(why)

def read(*args):
    need(args[0] in ('monitors','devices','configerrors','getoption','version'), 'query only')
    return json.loads(sp.check_output(['/usr/bin/hyprctl','-j',*args],timeout=3))

def errors(value):
    # Hyprland 0.56.2 may serialize a clean config as [""].
    return isinstance(value,list) and all(isinstance(k,str) and k.strip()=='' for k in value)

def option(name):
    answer=read('getoption','input.'+name)
    values=[answer[t] for t in ('int','bool','float','str') if t in answer]
    need(len(values)==1,'unknown option format')
    return values[0]

def collect():
    tag=read('version').get('tag')
    need(tag=='v0.56.2','review output schema on this release')
    need(errors(read('configerrors')),'configuration errors present')
    devices=read('devices')['mice']
    need(len(devices)==1 and devices[0]['name']=='apple-mtp-multi-touch' and devices[0]['scrollFactor']==-1, 'pointer or override')
    mon,=read('monitors')
    need(mon['name'].startswith('eDP-') and (mon['width'],mon['height'],mon['scale'],mon['transform'])==(3456,2234,2,0), 'display topology')
    keys=['sensitivity','follow_mouse','scroll_method','force_no_accel','accel_profile','scroll_points']+[
        'touchpad.'+k for k in ('tap_to_click','tap_and_drag','drag_3fg','drag_lock','clickfinger_behavior',
                               'disable_while_typing','scroll_factor','natural_scroll')]
    settings={k:option(k) for k in keys}
    for k in ('accel_profile','scroll_points','scroll_method'):
        need(settings[k] in ('','[[EMPTY]]','adaptive','2fg'),'unexpected custom settings')
    press=Path('/sys/module/hid_magicmouse/parameters/haptic_press')
    return dict(release=tag,internal_only=True,device_factor=-1,
                host_press=press.read_text().strip() if press.is_file() else 'unknown',settings=settings)
if __name__=='__main__':
    print(json.dumps(collect(),indent=2))
