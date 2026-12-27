#!/usr/bin/python3 -IB
"""Compare open-with routes on synthetic files. Every program that can start is a mock."""
from pathlib import Path
from urllib.parse import quote,unquote_to_bytes
import json
import os
import struct
import sys
import tempfile
from compression import zstd

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'tests'))
from lab import Lab

BLEND = b'BLENDER17-01v0502REND'+b'\0'*256
GODOT = b'; Engine configuration file.\n\nconfig_version=5\n\n[application]\n\nconfig/name="Test"\n'
PNG = b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR\0\0\0\1\0\0\0\1\x08\2\0\0\0'+b'\0'*32
MOV = struct.pack('>I4s4sI4s',20,b'ftyp',b'qt  ',0,b'qt  ')+struct.pack('>I4s',8,b'mdat')
KINDS = {'scene.blend':BLEND,'packed.blend':zstd.compress(BLEND*20),'scene.blend1':BLEND,
         'packed.blend1':zstd.compress(BLEND*20),'project.godot':GODOT,'take.mov':MOV,
         'frame_0001.png':PNG,'notes.txt':b'hello\n','notes.md':b'# Title\n',
         'folder':None,'frame_0001.exr':b'\x76\x2f\x31\x01\x02\0\0\0'+b'\0'*64,'missing.blend':False}
NAMES = ['two words.blend',' leading and trailing .blend','quote \' and ".blend','$(touch PWNED) `id`;&|<>*?.blend',
         'Ünïcode 日本語 🎬 e\u0301.blend','100% %f %U %20.blend','-dash.blend','#part?x=1.blend',
         'back\\slash \\x41 \\n.blend','new\nline.blend','scene:v2.blend','\u202egnp.blend']
ROUTES = {'xdg-open today':(False,{}),'A handler patch':(True,{}),'B gnome3 branch':(False,{'de':'gnome3'}),
          'C shim':(False,{'shim':HERE/'alternatives/xdg-open'}),'A and B':(True,{'de':'gnome3'}),
          'Files today':(False,None),'Files with A':(True,None)}


def local(arg):
    return os.fsdecode(unquote_to_bytes(arg[7:])) if arg.startswith('file:///') else arg


def judge(kind,path,log,code):
    """Return (ok, what the user gets)."""
    text = str(path)
    starts = [(n,[local(x) for x in a]) for n,a in log if n!='dialog']
    asked = [a for n,a in log if n=='dialog']
    if kind in ('frame_0001.exr','missing.blend'):
        return (code!=0 and not starts,'refused, exit '+str(code) if code and not starts else
                'exit '+str(code)+', '+(starts[0][0]+' opened' if starts else 'silent'))
    if not starts:
        return False,('dialog: '+asked[0][1] if asked else 'nothing opens, exit '+str(code))
    if len(starts)>1:
        return False,'started twice'
    name,args = starts[0]
    want = {'project.godot':('eyelinux-godot',['--editor','--path',str(path.parent)+'/']),
            'take.mov':('mpv',['--player-operation-mode=pseudo-gui','--',text]),
            'frame_0001.png':('imv',[text]),'notes.txt':('xdg-terminal-exec',['nvim',text]),
            'notes.md':('omawrite',[text]),'folder':('nautilus',['--new-window',text])
            }.get(kind,('eyelinux-blender',['--disable-autoexec',text]))
    if (name,args)==want:
        return True,'right application'
    if name=='nvim':
        return False,'nvim without a terminal'
    return False,('right application, wrong path' if name==want[0] else 'opens '+name)


def main(output=None):
    report = {}
    (HERE/'.work').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=HERE/'.work') as tmp:
        labs = {}
        for candidate in (False,True):
            lab = labs[candidate] = Lab(Path(tmp)/('patched' if candidate else 'today'),candidate)
            made = lab.handlers('install')
            assert made.returncode==0,made.stderr
            for name,data in KINDS.items():
                path = lab.root/'files'/name
                if data is None:
                    path.mkdir()
                elif data:
                    path.write_bytes(data)
            (lab.root/'files/names').mkdir()
            for name in NAMES:
                (lab.root/'files/names'/name).write_bytes(BLEND)
        for route,(candidate,how) in ROUTES.items():
            lab,rows,odd = labs[candidate],{},{}
            for kind in KINDS:
                path = lab.root/'files'/kind
                log = lab.files([path]) if how is None else lab.open(str(path),**how)
                rows[kind] = judge(kind,path,log,lab.result.returncode)
            for form in ('path','url') if how is not None else ('path',):
                for name in NAMES:
                    path = lab.root/'files/names'/name
                    target = str(path) if form=='path' else 'file://'+quote(str(path))
                    log = lab.files([path]) if how is None else lab.open(target,**how)
                    odd[form+' '+ascii(name)] = judge(name,path,log,lab.result.returncode)
            assert not list(lab.root.rglob('PWNED')),'A file name was executed'
            report[route] = dict(kinds={k:dict(ok=o,result=r) for k,(o,r) in rows.items()},
                                 names={k:dict(ok=o,result=r) for k,(o,r) in odd.items()})
            print(f'{route:16} files {sum(o for o,_ in rows.values())}/{len(rows)}'
                  f'  names {sum(o for o,_ in odd.values())}/{len(odd)}',flush=True)
    for kind in KINDS:
        print(f'\n{kind}')
        for route in ROUTES:
            cell = report[route]['kinds'][kind]
            print(f"  {'ok ' if cell['ok'] else 'BAD'} {route:16} {cell['result']}")
    for route in ROUTES:
        bad = {k:v['result'] for k,v in report[route]['names'].items() if not v['ok']}
        if bad:
            print('\nnames',route,len(bad),*(f'\n  {k}  {v}' for k,v in list(bad.items())[:6]))
    if output:
        Path(output).write_text(json.dumps(report,indent=1,ensure_ascii=True)+'\n')


if __name__=='__main__':
    main(*sys.argv[1:])
