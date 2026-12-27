#!/usr/bin/python3 -IBS
"""Remove the camera strip from a logged-out console. Previews unless --apply is given.

The normal remover needs a working panel and Omarchy shell, and it only accepts the release now in
summit/cutout. This uses that same remover, from a frozen copy, with its live checks off. It accepts
either pinned release or a mix of them. An edited file, layout or include still stops it.
"""
from pathlib import Path
import hashlib,os,sys,types
HERE=Path(__file__).resolve().parent
MANAGER='9b11e7ad62b7f39caa9fbc40b599e36728cca729f2c95d3304dbaea038d00a28'
KNOWN={'eyelinux_cutout.lua':{'210c09e1e083c3832de31f67a53377970f987d832ab06e2dc713e7a28c863cf8',
                              'cf0a6e33f31ee57c80c52b0ac2b684484e994c916887608eb38a51db3e089394'},
       'Cutout.qml':{'91e20ff2ff9b27a6c744bb0ea237ca8475415014a6220405ac997707468cc6af',
                     'e8db7058cb4785172934b64e086293b3f80be1e81323a5f755de85b6f1913615'},
       'manifest.json':{'c9d93af5d94411da12f31ef65557e8e4ef0650ef38cf9e9837528d4f3c81ce0e',
                        '06f68e1f24bc04bd434354a1b7ee53db3acee214200bd78d3741d75eb483d444'}}
def manager():
    path=HERE/'camera-original/manage.py'
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=MANAGER:raise ValueError('The saved remover changed')
    m=types.ModuleType('cutout_original');m.__file__=str(path)
    exec(compile(raw,m.__file__,'exec'),vars(m))
    return m
def undo(home,commit=False):
    m=manager()
    class Offline(m.Setup):
        def files(self):
            found=[]
            for p in (self.lua,*(self.drop/n for n in m.PIECES)):
                data=m.regular(p)[0]
                m.require(m.sha(data) in KNOWN[p.name],'Edited file, keeping it: '+p.name)
                found.append((p,data))
            return found
    return Offline(home,live=False).apply('undo',commit)
def main(argv):
    if argv not in ([],['--apply']):raise ValueError('Use --apply or no option')
    if os.geteuid()==0:raise ValueError('Use the desktop account')
    if any(os.environ.get(k) for k in ('WAYLAND_DISPLAY','HYPRLAND_INSTANCE_SIGNATURE')):
        raise ValueError('Log out first. In a working desktop use summit/cutout/manage.py undo')
    os.umask(0o077)
    print(undo(Path.home(),bool(argv)))
if __name__=='__main__':
    try:main(sys.argv[1:])
    except (OSError,KeyError,ValueError,RuntimeError) as e:sys.exit('Stopped: '+str(e))
