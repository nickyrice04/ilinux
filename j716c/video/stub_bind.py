"""Stand-in for live_bind.py in rehearsals. Same messages, no root, no device. Argument: kmsg, die, busy or nothing."""
import json,select,sys,time
say=lambda **k:(sys.stdout.write(json.dumps(k)+'\n'),sys.stdout.flush())
how=sys.argv[1] if len(sys.argv)>1 else ''; b=sys.stdin.buffer.read(73728); assert len(b)==73728
say(before=dict(current_state='on')); time.sleep(.4); say(bound=True); t=time.monotonic(); n=0
while not select.select([sys.stdin.buffer],[],[],.2)[0]:
    n+=1
    if n%25==0: say(domain=dict(current_state='off-0'))
    if how=='die' and time.monotonic()-t>4: sys.exit(1)
    if how=='kmsg' and time.monotonic()-t>4: say(kernel='avd 2309080000.avd: frame tag 0x1 timed out',level=3); say(alarm='avd 2309080000.avd: frame tag 0x1 timed out'); select.select([sys.stdin.buffer],[],[],6); break
say(released=how!='busy',path_ok=True,after=dict(current_state='on'))
