"""Read lid, panel and lock state only. No action on the display."""
import time, subprocess, json
start=time.monotonic()
previous=None
closed=False
opened=None
def output(*args):
    return subprocess.check_output(args,text=True,timeout=2).strip()
while time.monotonic()-start<100:
    lid=output("busctl","get-property","org.freedesktop.login1","/org/freedesktop/login1","org.freedesktop.login1.Manager","LidClosed")
    panel=next((m["dpmsStatus"] for m in json.loads(output("hyprctl","-j","monitors")) if m["name"]=="eDP-1"),None)
    lock=output("omarchy-shell","lock","isLocked")
    now=time.monotonic()
    state=(lid,panel,lock)
    if state!=previous:
        print(round(now-start,3),"closed",lid,"dpms",panel,"locked",lock,flush=True)
        previous=state
    if lid=="b true": closed=True
    if closed and lid=="b false":
        if opened is None: opened=now
        if now-opened>2: break
    time.sleep(.11 if closed else .24)
