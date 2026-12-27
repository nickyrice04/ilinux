#!/usr/bin/python3 -IB
"""Count programs and time one open on mocks. One niced core, so treat times as a rough scale."""
from pathlib import Path
import json
import statistics
import subprocess as sp
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE/'tests')]
from lab import Lab, TOOLS
from matrix import BLEND, MOV

ROUTES = {'xdg-open':{},'gnome3 branch':{'de':'gnome3'}}


def counted(lab):
    """Replace each helper with a wrapper that records its start."""
    for name in [*TOOLS,'xdg-open','xdg-mime']:
        tool = lab.root/'bin'/name
        if tool.is_symlink():
            real = tool.readlink()
            tool.unlink()
            tool.write_text(f'#!/usr/bin/sh\necho {name} >> "$LAB_COUNT"\nexec {real} "$@"\n')
            tool.chmod(0o700)


def main(output=None):
    report = {'programs':{},'milliseconds':{},'caller held for a 1 s application':{}}
    (HERE/'.work').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=HERE/'.work') as tmp:
        for mode in ('count','time'):
            lab = Lab(Path(tmp)/mode,True)
            assert lab.handlers('install').returncode==0
            # Desktop detection asks the bus once and X twice. Stand-ins answer "not GNOME, not Xfce".
            for name in ('dbus-send','xprop'):
                tool = lab.root/'bin'/name
                tool.write_text(f'#!/bin/sh\n[ -z "$LAB_COUNT" ] || echo {name} >> "$LAB_COUNT"\nexit 1\n')
                tool.chmod(0o700)
            files = {'scene.blend':BLEND,'take.mov':MOV}
            for name,data in files.items():
                (lab.root/'files'/name).write_bytes(data)
            (lab.root/'files/folder').mkdir()
            if mode=='count':
                counted(lab)
                for name in files:
                    for route,how in ROUTES.items():
                        tally = lab.root/'count'
                        tally.unlink(missing_ok=True)
                        assert lab.open(str(lab.root/'files'/name),LAB_COUNT=str(tally),**how)
                        names = tally.read_text().split()
                        report['programs'][name+', '+route] = dict(total=len(names),
                            **{k:names.count(k) for k in sorted(set(names))})
                continue
            samples = {}
            for turn in range(10):
                for route,how in (list(ROUTES.items())[::-1] if turn%2 else ROUTES.items()):
                    for name in files:
                        start = time.time_ns()
                        assert lab.open(str(lab.root/'files'/name),**how)
                        done = next((lab.root/'log').glob('*.done')).stat().st_mtime_ns
                        samples.setdefault(name+', '+route,[]).append((done-start)/1e6)
            for key,values in samples.items():
                report['milliseconds'][key] = dict(median=round(statistics.median(values),1),
                                                   low=round(min(values),1),high=round(max(values),1),n=len(values))
            for route,how in ROUTES.items():
                # Like Blender's path_open, do not capture output. A detached child would hold the pipe.
                lab.clear()
                env = dict(lab.env,LAB_HOLD='1',**({'DE':how['de']} if how else {}))
                start = time.monotonic()
                sp.check_call([lab.root/'bin/xdg-open',lab.root/'files/folder'],env=env,
                              stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
                report['caller held for a 1 s application'][route] = round(time.monotonic()-start,2)
                assert lab.log()[0][0]=='nautilus'
    text = json.dumps(report,indent=1)
    print(text)
    if output:
        Path(output).write_text(text+'\n')


if __name__=='__main__':
    main(*sys.argv[1:])
