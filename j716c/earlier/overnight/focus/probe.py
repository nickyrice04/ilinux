"""Send generated layer names to the installed Qt event parser in an isolated directory.

No windows. No compositor access, user input, desktop session or film assets.
"""
import os
from pathlib import Path
import selectors, socket, subprocess as sp, tempfile, time
QML = """import QtQuick
import Quickshell
import Quickshell.Hyprland

ShellRoot {
    Connections {
        target: Hyprland
        function onRawEvent(event) {
            if (event.name !== "openlayer") return
            const name = event.data
            const allowed = name === "eyelinux-handoff" || name === "omarchy-background" ||
                            name === "omarchy-bar" || name === "omarchy-dock" || name === "omarchy-notifications"
            console.log("SIM",typeof name,JSON.stringify(String(name)),allowed)
        }
    }
    Timer { interval: 1200; running: true; onTriggered: Qt.quit() }
}
"""
def validate(text):
    lines=[s.split('SIM ',1)[1] for s in text.splitlines() if 'SIM ' in s]
    for line in lines:print(line)
    if len(lines)!=7:
        print(text[-900:])
        raise ValueError('incomplete isolated event probe')
    return lines
def run():
    with tempfile.TemporaryDirectory(prefix='focus-',dir='/tmp') as td, selectors.DefaultSelector() as sel:
        home=Path(td)
        mock=home/'hypr/simulation'
        mock.mkdir(parents=True)
        q=home/'shell.qml'
        q.write_text(QML)
        env=dict(PATH='/usr/bin:/bin',HOME=td,LANG='C.UTF-8',XDG_RUNTIME_DIR=td,
                 XDG_CACHE_HOME=td,XDG_CONFIG_HOME=td,QT_QPA_PLATFORM='offscreen',
                 DBUS_SESSION_BUS_ADDRESS=f'unix:path={td}/absent',HYPRLAND_INSTANCE_SIGNATURE='simulation',
                 QT_QUICK_BACKEND='software',QML_DISABLE_DISK_CACHE='1')
        sockets=[]
        for name in ['.socket.sock','.socket2.sock']:
            sk=socket.socket(socket.AF_UNIX)
            sk.bind(str(mock/name))
            sk.listen(8)
            sel.register(sk,selectors.EVENT_READ,name)
            sockets.append(sk)
        p=sp.Popen(['/usr/bin/quickshell','--no-color','-p',q],env=env,cwd=home,stdout=sp.PIPE,stderr=sp.STDOUT)
        try:
            deadline=time.monotonic()+4
            while p.poll() is None and time.monotonic()<deadline:
                for key,_ in sel.select(.05):
                    c,_=key.fileobj.accept()
                    sockets.append(c)
                    c.settimeout(.2)
                    if key.data=='.socket2.sock':
                        for n in ['eyelinux-handoff','omarchy-background','omarchy-bar','omarchy-dock',
                                  'omarchy-notifications','omarchy-polkit','other']:
                            c.sendall(('openlayer>>'+n+'\n').encode())
                    else:
                        req=c.recv(512)
                        c.sendall(b'{}' if b'active' in req else b'[]')
                        c.close()
            output=p.communicate(timeout=1)[0]
        finally:
            if p.poll() is None:p.kill()
            p.wait()
            for s in sockets:s.close()
        return validate(output.decode(errors='replace'))
if __name__=='__main__': run()
