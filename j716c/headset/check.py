#!/usr/bin/env python3
"""check.py: with a Bluetooth headset connected, does sound jump to the laptop speakers when an app opens or closes the headset's microphone?
Plays a quiet tone for about 40 s and opens the microphone three times for 5 s, like a call does. NOTHING IS RECORDED: the microphone data goes straight to /dev/null.
Watches where PipeWire sends the tone. Changes no setting. ./check.py --test checks the reading of events without sound."""
import json, math, struct, subprocess as sp, sys, tempfile, threading, time, wave
TONE, MIC = 'headset-check-tone', 'headset-check-mic'

class Graph:
    """Follows pw-dump -m and keeps (time, kind) for the tone: 'headset', 'other' or 'none'."""
    def __init__(s): s.o, s.log, s.mic = {}, [], []
    def props(s, i): return ((s.o.get(i) or {}).get('info') or {}).get('props') or {}
    def headset(s, i): p = s.props(i); return p.get('device.api') == 'bluez5' or str(p.get('node.name', '')).startswith('bluez_')
    def feed(s, items, t):
        for x in items:
            if x.get('info', 0) is None and 'type' not in x: s.o.pop(x['id'], None)
            else:
                old = s.o.get(x['id'], {}); new = {**old, **x}
                if old.get('info') and x.get('info'): new['info'] = {**old['info'], **x['info']}
                s.o[x['id']] = new
        for name, log, end, far in ((TONE, s.log, 'output-node-id', 'input-node-id'), (MIC, s.mic, 'input-node-id', 'output-node-id')):
            me = {i for i in s.o if s.props(i).get('node.name') == name}
            to = {x['info'].get(far) for x in s.o.values() if str(x.get('type', '')).endswith(':Link') and x.get('info') and x['info'].get(end) in me}
            kind = 'none' if not to else 'headset' if all(s.headset(i) for i in to) else 'other'
            if me and (not log or log[-1][1] != kind): log.append((t, kind))
def spans(log, end): return [(k, t, (log[i + 1][0] if i + 1 < len(log) else end) - t) for i, (t, k) in enumerate(log)]
def watch(stream, g):
    d, buf = json.JSONDecoder(), ''
    while chunk := stream.read1(1 << 16):
        t = time.monotonic(); buf += chunk.decode(errors='replace')
        while buf := buf.lstrip():
            try: v, n = d.raw_decode(buf)
            except ValueError: break
            g.feed(v, t); buf = buf[n:]
def verdict(log, end):
    first = next((i for i, (_, k) in enumerate(log) if k == 'headset'), None)
    if first is None: return None, 'the tone never reached the headset'
    s = spans(log[first:], end)[1:]; leak = [round(d * 1000) for k, _, d in s if k == 'other']; gap = [round(d * 1000) for k, _, d in s if k == 'none']
    return bool(leak), f'silent gaps: {gap or "none"} ms; on the laptop speakers: {leak or "never"}' + (' ms' if leak else '')

def test():
    node = lambda i, n, **p: dict(id=i, type='PipeWire:Interface:Node', info=dict(props={'node.name': n, **p})); link = lambda i, a, b: dict(id=i, type='PipeWire:Interface:Link', info={'output-node-id': a, 'input-node-id': b}); gone = lambda i: dict(id=i, info=None)
    base = [node(1, TONE), node(2, 'bluez_output.x', **{'device.api': 'bluez5'}), node(3, 'sgv2.voicing.j716'), link(9, 1, 2)]
    g = Graph(); g.feed(base, 0); g.feed([gone(9), gone(2)], 1.0); g.feed([node(2, 'bluez_output.x')], 1.15); g.feed([link(10, 1, 2)], 1.15); assert verdict(g.log, 2) == (False, 'silent gaps: [150] ms; on the laptop speakers: never'), verdict(g.log, 2)
    g = Graph(); g.feed(base, 0); g.feed([gone(9)], 1.0); g.feed([link(10, 1, 3)], 1.05); g.feed([gone(10), link(11, 1, 2)], 1.3); assert verdict(g.log, 2) == (True, 'silent gaps: [50] ms; on the laptop speakers: [250] ms'), verdict(g.log, 2)
    g = Graph(); g.feed([node(1, TONE), node(3, 'x'), link(9, 1, 3)], 0); assert verdict(g.log, 1)[0] is None
    import io; g = Graph(); raw = (json.dumps(base, indent=1) + '\n' + json.dumps([gone(9)])).encode(); r = io.BytesIO(raw); r.read1 = (lambda n, f=r.read: f(37)); watch(r, g); assert [k for _, k in g.log] == ['headset', 'none']
    print('OK')

def main():
    sinks = json.loads(sp.run(['pw-dump'], capture_output=True, text=True, check=True).stdout); names = [((x.get('info') or {}).get('props') or {}) for x in sinks]
    if not any(p.get('media.class') == 'Audio/Sink' and p.get('device.api') == 'bluez5' for p in names): sys.exit('No Bluetooth headset is connected. Connect it, choose it as the output, and run this again.')
    source = next((p['node.name'] for p in names if p.get('media.class') == 'Audio/Source' and str(p.get('node.name', '')).startswith('bluez_')), None)
    if not source: sys.exit('The headset offers no microphone, so it never changes mode. Nothing to check.')
    print('A quiet tone plays for 40 s. The microphone opens three times. Nothing is recorded.', flush=True); g = Graph(); run = []
    with tempfile.NamedTemporaryFile(suffix='.wav') as f:
        with wave.open(f.name, 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(b''.join(struct.pack('<h', int(1000 * math.sin(2 * math.pi * 440 * i / 48000))) for i in range(48000 * 45)))
        try:
            m = sp.Popen(['pw-dump', '-m', '-N'], stdout=sp.PIPE); run.append(m); threading.Thread(target=watch, args=(m.stdout, g), daemon=True).start(); time.sleep(1)
            run.append(sp.Popen(['pw-cat', '-p', '-P', json.dumps({'node.name': TONE, 'media.role': 'Communication'}), f.name])); time.sleep(5)
            for _ in range(3):
                r = sp.Popen(['pw-cat', '-r', '-a', '--target', source, '-P', json.dumps({'node.name': MIC}), '/dev/null'], stderr=sp.DEVNULL); run.append(r); time.sleep(5); r.terminate(); r.wait(5); time.sleep(6)
            end = time.monotonic()
        finally:
            for p in run: p.terminate()
    bad, text = verdict(g.log, end); print(text); print(f'microphone reached the headset: {"yes" if any(k == "headset" for _, k in g.mic) else "no"}; the headset changed mode {sum(k == "none" for _, k in g.log)} times')
    print({None: 'No result.', True: 'The fix is worth installing.', False: 'No sound reached the laptop speakers. Leave it as it is.'}[bad])
if __name__ == '__main__': test() if sys.argv[1:] == ['--test'] else main()
