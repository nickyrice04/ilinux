#!/usr/bin/python3 -IB
# SPDX-License-Identifier: MIT
"""Create one isolated 60 Hz window and verify the client backend from the compositor."""
import json
import os
from pathlib import Path
import re
import socket
import subprocess as sp
import sys
import time

DEPS=Path('/fixture/deps')
SWAY=DEPS/'sway/usr/bin'
R=Path('/tmp/seat')
XFILE=Path('/tmp/x-display')
LIBS=':'.join(str(DEPS/k/'usr/lib') for k in ('wlroots0.20','libliftoff','libdisplay-info'))


def need(ok,message):
    if not ok:
        raise RuntimeError(message)


def wait_ready(test,child,timeout=6):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        need(child.poll() is None,'child stopped before the private window was ready')
        result=test()
        if result:
            return result
        time.sleep(.04)
    raise RuntimeError('private display timeout')


def ready():
    paths=[p for p in R.glob('wayland-*') if p.is_socket()]
    ipc=[p for p in R.glob('sway-ipc.*.sock') if p.is_socket()]
    x=XFILE.read_text().strip() if XFILE.exists() else ''
    if len(paths)==len(ipc)==1 and re.fullmatch(r':[0-9]+',x):
        return paths[0].name,str(ipc[0]),x


def clients(node):
    if node.get('shell'):
        yield node['shell']
    for child in node.get('nodes',[])+node.get('floating_nodes',[]):
        yield from clients(child)


def main():
    platform=sys.argv[1]
    need(platform in ('wayland','x11') and sys.argv[2]=='/usr/bin/chromium','unexpected renderer')
    need(socket.gethostname()=='webapps-lab' and Path.cwd()==Path('/tmp/home') and
         not any(k in os.environ for k in ('WAYLAND_DISPLAY','DISPLAY','DBUS_SESSION_BUS_ADDRESS')) and
         not any(Path('/dev').glob('video*')) and not Path('/dev/snd').exists() and
         not Path('/dev/input').exists() and not any(Path('/dev/dri').glob('card*')) and
         not any(Path('/run').glob('user/*')) and not list(Path('/tmp').glob('.X*-lock')),
         'requires the disposable, device-filtered test namespace')
    os.umask(0o077)
    R.mkdir()
    conf=R/'sway.conf'
    hz=int(os.environ.get("EYE_REFRESH","60"))
    need(hz in (60,120),'unexpected display refresh')
    conf.write_text(f'output HEADLESS-1 mode 1280x800@{hz}Hz\n'
                    'font monospace 10\ndefault_border none\n'
                    'xwayland force\nexec /usr/bin/printenv DISPLAY > /tmp/x-display\n')
    common=dict(os.environ,XDG_RUNTIME_DIR=str(R),XDG_SESSION_TYPE='wayland',XDG_CURRENT_DESKTOP='sway')
    compositor=dict(common,PATH=str(SWAY)+':/usr/bin',LD_LIBRARY_PATH=LIBS,
                    WLR_BACKENDS='headless',WLR_RENDERER='pixman',WLR_LIBINPUT_NO_DEVICES='1',
                    WLR_HEADLESS_OUTPUTS='1',LIBGL_ALWAYS_SOFTWARE='1',GALLIUM_DRIVER='softpipe',LP_NUM_THREADS='1')
    if os.environ.get('EYE_COMPOSITOR')=='gles2':
        nodes=list(Path('/dev/dri').glob('renderD*'))
        need(len(nodes)==1 and nodes[0].is_char_device(),'need one isolated render device')
        del compositor['LIBGL_ALWAYS_SOFTWARE'],compositor['GALLIUM_DRIVER']
        compositor.update(WLR_RENDERER='gles2',WLR_RENDER_DRM_DEVICE=str(nodes[0]))
    procs=[]
    try:
        server=sp.Popen([SWAY/'sway','-c',conf],env=compositor,stdin=sp.DEVNULL)
        procs.append(server)
        wl,ipc,x=wait_ready(ready,server)
        def query(kind):
            return json.loads(sp.check_output([SWAY/'swaymsg','-s',ipc,'-r','-t',kind],
                                              timeout=2,env=compositor))
        outputs=query('get_outputs')
        need(len(outputs)==1 and outputs[0]['name']=='HEADLESS-1' and
             outputs[0]['current_mode']['refresh']==1000*hz,'wrong test screen')
        app=dict(common,WAYLAND_DISPLAY=wl,DISPLAY=x)
        # Advertise a keyboard on this empty seat. No event generator or real input.
        seat=sp.Popen(['/usr/bin/wtype','-s','590000'],env=app,stdin=sp.DEVNULL)
        procs.append(seat)
        wait_ready(lambda:any(x['type']=='keyboard' for x in query('get_inputs')),seat)
        child=sp.Popen(sys.argv[2:],env=app,pass_fds=(3,4),stdin=sp.DEVNULL)
        procs.append(child)
        os.close(3)
        os.close(4)
        shells=wait_ready(lambda:list(clients(query('get_tree'))),child,12)
        expected='xdg_shell' if platform=='wayland' else 'xwayland'
        need(set(shells)=={expected},'client used wrong compositor route')
        print('EYE-SURFACE '+expected+' 1280x800@'+str(hz),flush=True)
        return child.wait()
    finally:
        for p in reversed(procs):
            if p.poll() is None:
                p.terminate()
                try:p.wait(timeout=1)
                except sp.TimeoutExpired:
                    p.kill()
                    p.wait()


if __name__=='__main__':sys.exit(main())
