"""A real WebRTC video call between two headless Chromiums, with a recorded clip as the camera.

usage: call.py OUT.json [--dump] [--secs=N] [--order=ab|ba] CASE...     CASE = codec:clip:kbit   e.g. VP8:four-720:1500
       codec  VP8 VP9 AV1 H264, or VP8x3 / VP9x3 (three sizes at once, as group calls send: simulcast / layered)

The sender's browser and the receiver's are separate, so only the sender's processes are counted. "rest" is the same call
with sending paused (capture still running); the difference is what encoding and sending cost. --dump also saves what the
encoder produced, for the quality comparison (never used for the cost runs).
Must run inside ./box.sh: no camera, no microphone, no network, browser sandbox on."""
import http.server, json, os, re, secrets, shutil, signal, struct, subprocess as sp, sys, threading, time
from pathlib import Path
H = Path(__file__).resolve().parent; W = H/'work'; CHROME = '/usr/lib/chromium/chromium'; TICK = os.sysconf('SC_CLK_TCK')
assert not list(Path('/dev').glob('video*')) and not Path('/dev/snd').exists(), 'run it through box.sh'

SEND = '''<script>
const C=%s, post=(p,b)=>fetch(p,{method:'POST',body:typeof b=='string'||b instanceof Blob||b instanceof ArrayBuffer?b:JSON.stringify(b)}), wait=async p=>(await fetch(p)).json(), nap=s=>new Promise(r=>setTimeout(r,s*1e3));
const W=`const L=[];onmessage=async e=>{if(e.data=='end'){for(const x of L)postMessage(x,[x.d]);postMessage(0)}};onrtctransform=e=>{const r=e.transformer.readable.getReader(),w=e.transformer.writable.getWriter();(async()=>{for(;;){const{value:f,done}=await r.read();if(done)return;L.push({t:f.timestamp,k:f.type,w:f.getMetadata().width,h:f.getMetadata().height,d:f.data.slice(0)});w.write(f)}})()}`;
(async()=>{try{
 const s=await navigator.mediaDevices.getUserMedia({video:{width:{exact:C.w},height:{exact:C.h},frameRate:{ideal:30}}}), t=s.getVideoTracks()[0], pc=new RTCPeerConnection(), cand=[];
 pc.onicecandidate=e=>{if(e.candidate)cand.push(e.candidate)};
 const svc=C.x3&&C.codec=='VP9', enc=svc?[{maxBitrate:C.kbit*1e3,maxFramerate:30,scalabilityMode:'L3T3_KEY'}]:C.x3?[{rid:'q',scaleResolutionDownBy:4,maxBitrate:150e3},{rid:'h',scaleResolutionDownBy:2,maxBitrate:500e3},{rid:'f',maxBitrate:C.kbit*1e3}]:[{maxBitrate:C.kbit*1e3,maxFramerate:30}];
 const tr=pc.addTransceiver(t,{direction:'sendonly',sendEncodings:enc}), all=RTCRtpSender.getCapabilities('video').codecs, c=all.filter(x=>x.mimeType.toUpperCase()=='VIDEO/'+C.codec&&(C.codec!='VP9'||x.sdpFmtpLine=='profile-id=0')&&(C.codec!='H264'||/packetization-mode=1/.test(x.sdpFmtpLine)&&/42(e0|00)/.test(x.sdpFmtpLine)));
 tr.setCodecPreferences(c.slice(0,1).concat(all.filter(x=>/rtx/.test(x.mimeType))));
 let wk;if(C.dump){wk=new Worker(URL.createObjectURL(new Blob([W])));tr.sender.transform=new RTCRtpScriptTransform(wk,{})}
 await pc.setLocalDescription();await new Promise(r=>{if(pc.iceGatheringState=='complete')r();else pc.onicegatheringstatechange=()=>pc.iceGatheringState=='complete'&&r()});
 await post('/offer',pc.localDescription);const a=await wait('/answer');
 a.sdp=a.sdp.replace(/(a=fmtp:\\d+ (?!apt)[^\\r\\n]*)/g,'$1;x-google-start-bitrate='+C.kbit);if(!/x-google-start/.test(a.sdp)){const m=a.sdp.match(/m=video \\S+ \\S+ (\\d+)/)[1];a.sdp=a.sdp.replace(new RegExp('(a=rtpmap:'+m+' [^\\r\\n]*)'),'$1\\r\\na=fmtp:'+m+' x-google-start-bitrate='+C.kbit)}
 if(C.x3&&!svc){const L=a.sdp.trimEnd().split('\\r\\n'),o=pc.localDescription.sdp.split('\\r\\n').filter(x=>/^a=extmap:.*(rtp-stream-id|sdes:mid)/.test(x));for(const x of o)if(!L.includes(x))L.push(x);a.sdp=L.concat(['a=rid:q recv','a=rid:h recv','a=rid:f recv','a=simulcast:recv q;h;f','']).join('\\r\\n')}
 await pc.setRemoteDescription(a);
 const stats=async()=>{const o={rtp:[]};(await pc.getStats()).forEach(r=>{if(r.type=='outbound-rtp')o.rtp.push(r);if(r.type=='media-source')o.src=r;if(r.type=='codec')o.codec=r.mimeType+' '+(r.sdpFmtpLine||'');if(r.type=='candidate-pair'&&r.nominated)o.bwe=r.availableOutgoingBitrate});return o};
 const on=async v=>{const p=tr.sender.getParameters();p.encodings.forEach(e=>e.active=v);await tr.sender.setParameters(p)};
 const win=async(name,v)=>{await on(v);await nap(name==C.plan[0]?Math.max(C.lead,v?C.warm:3):v?C.warm:Math.max(3,C.settle));const a=await stats();await post('/mark',name+':0');await nap(C.secs);const b=await stats();await post('/mark',name+':1');await post('/stats',{name,a,b})};
 for(const x of C.plan)await win(x,!x.startsWith('rest'));
 if(wk){const L=[];await new Promise(r=>{wk.onmessage=e=>e.data?L.push(e.data):r();wk.postMessage('end')});for(let i=0;i<L.length;i+=60){const P=[];for(const f of L.slice(i,i+60)){const h=new Uint32Array(5);h.set([f.t>>>0,f.k=='key'?1:0,f.w||0,f.h||0,f.d.byteLength]);P.push(h,f.d)}await post('/frames',new Blob(P))}}
 await post('/done',{ok:true,settings:t.getSettings()});
}catch(e){await post('/done',{ok:false,error:e.name+': '+e.message})}})()</script>'''
RECV = '''<video id=v muted autoplay playsinline></video><script>
const DROP=/*DROP*/0,W=`onrtctransform=e=>{const r=e.transformer.readable.getReader(),w=e.transformer.writable.getWriter();let n=0;(async()=>{for(;;){const{value:f,done}=await r.read();if(done)return;if(!n&&f.type=='key'){n=1;w.write(f)}}})()}`;
(async()=>{const pc=new RTCPeerConnection();pc.ontrack=e=>{if(DROP)e.receiver.transform=new RTCRtpScriptTransform(new Worker(URL.createObjectURL(new Blob([W]))),{});v.srcObject=new MediaStream([e.track])};
 await pc.setRemoteDescription(await(await fetch('/offer')).json());await pc.setLocalDescription(await pc.createAnswer());
 await new Promise(r=>{if(pc.iceGatheringState=='complete')r();else pc.onicegatheringstatechange=()=>pc.iceGatheringState=='complete'&&r()});
 await fetch('/answer',{method:'POST',body:JSON.stringify(pc.localDescription)})})()</script>'''

def family(root):
    kids = {}
    for p in Path('/proc').glob('[0-9]*'):
        try: s = (p/'stat').read_text(); kids.setdefault(int(s.rsplit(')', 1)[1].split()[1]), []).append(int(p.name))
        except OSError: pass
    out, todo = [], [root]
    while todo: x = todo.pop(); out.append(x); todo += kids.get(x, [])
    return out
def cpu(root):
    o = {}
    for pid in family(root):
        try: a = Path(f'/proc/{pid}/cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace'); f = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
        except OSError: continue
        k = (re.search(r'--utility-sub-type=\S*?(\w+)\s', a) or re.search(r'--type=(\S+)', a) or [0, 'browser'])[1]
        o[k] = o.get(k, 0) + (int(f[11]) + int(f[12]))/TICK
    return o
def confined(root):
    """Sandbox really on: every renderer must run under a seccomp filter."""
    r = []
    for pid in family(root):
        try: a = Path(f'/proc/{pid}/cmdline').read_bytes()
        except OSError: continue
        if b'--type=renderer' in a: r.append('Seccomp:\t2' in Path(f'/proc/{pid}/status').read_text())
    return bool(r) and all(r)

def case(spec, secs, warm, dump, plan, tick=lambda name, edge: None, lead=0, settle=0, drop=False):
    codec, clip, kbit = spec.split(':'); x3 = codec.endswith('x3'); src = H/f'src/{clip}.y4m'
    w, h = (int(x[1:]) for x in src.open('rb').readline().split()[1:3])
    cfg = dict(codec=codec.removesuffix('x3'), x3=x3, w=w, h=h, kbit=int(kbit), secs=secs, warm=warm, dump=dump, plan=plan, lead=lead, settle=settle, drop=drop)
    box, ev, got = {}, {k: threading.Event() for k in ('offer', 'answer', 'done')}, dict(marks={}, stats=[], frames=b'')
    class S(http.server.BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        def log_message(self, *a): pass
        def out(self, b, t='application/json'):
            self.send_response(200); self.send_header('Content-Type', t); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            p = self.path[1:]
            if p == 'send': return self.out((SEND % json.dumps(cfg)).encode(), 'text/html')
            if p == 'recv': return self.out(RECV.replace('/*DROP*/0', '1' if drop else '0').encode(), 'text/html')
            if p in ('offer', 'answer') and ev[p].wait(20): return self.out(box[p])
            self.send_error(404)
        def do_POST(self):
            p = self.path[1:]; b = self.rfile.read(int(self.headers['Content-Length']))
            if p in ev: box[p] = b; ev[p].set()
            elif p == 'mark':
                n, e = b.decode().rsplit(':', 1); got['marks'][n, int(e)] = (time.monotonic(), cpu(ps[0].pid)); tick(n, int(e))
            elif p == 'stats': got['stats'].append(json.loads(b))
            elif p == 'frames': got['frames'] += b
            self.out(b'{}')
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), S); srv.daemon_threads = True; threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{srv.server_port}/'; ps, dirs = [], []
    def browser(page, *more):
        d = W/('chrome-'+secrets.token_hex(4)); dirs.append(d)
        ps.append(sp.Popen([CHROME, '--headless=new', f'--user-data-dir={d}', '--no-first-run', '--no-default-browser-check', '--password-store=basic', '--disable-background-networking',
            '--disable-component-update', '--disable-sync', '--disable-extensions', '--mute-audio', '--autoplay-policy=no-user-gesture-required', '--allow-loopback-in-peer-connection',
            '--disable-features=WebRtcHideLocalIpsWithMdns', *more, base+page], stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=open(W/f'chrome-{page}.log', 'w'), start_new_session=True))
    try:
        browser('send', '--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', f'--use-file-for-fake-video-capture={src}'); browser('recv')
        ok = ev['done'].wait(25 + lead + len(plan)*(secs+warm) + (40 if dump else 0)); sandbox = confined(ps[0].pid)
    finally:
        for p in ps:
            for s in (signal.SIGTERM, signal.SIGKILL):
                try: os.killpg(p.pid, s); p.wait(4); break
                except ProcessLookupError: break
                except sp.TimeoutExpired: pass
        srv.shutdown()
        for d in dirs: shutil.rmtree(d, ignore_errors=True)
    r = dict(case=spec, plan=plan, secs=secs, done=json.loads(box['done']) if ok else {'ok': False, 'error': 'no answer in time'}, renderer_sandboxed=sandbox, windows=[])
    for n in plan:
        if (n, 1) not in got['marks']: continue
        (t0, a), (t1, b) = got['marks'][n, 0], got['marks'][n, 1]; st = next(s for s in got['stats'] if s['name'] == n)
        win = dict(name=n, cores=round(sum(b.values())-sum(a.values()), 3)/(t1-t0), by_process={k: round((v-a.get(k, 0))/(t1-t0), 3) for k, v in b.items() if v-a.get(k, 0) > .01*(t1-t0)}, codec=st['b'].get('codec'), estimate_kbit=round((st['b'].get('bwe') or 0)/1e3), streams=[])
        win['cores'] = round(win['cores'], 3)
        for q in st['b']['rtp']:
            p = next((x for x in st['a']['rtp'] if x['id'] == q['id']), {}); d = lambda k: q.get(k, 0)-p.get(k, 0); f = d('framesEncoded')
            win['streams'].append(dict(rid=q.get('rid'), encoder=q.get('encoderImplementation'), hardware=q.get('powerEfficientEncoder'), size=[q.get('frameWidth'), q.get('frameHeight')], frames=f, fps=round(f/(t1-t0), 2),
                encode_ms=round(d('totalEncodeTime')/f*1e3, 2) if f else None, kbit=round(d('bytesSent')*8/(t1-t0)/1e3), qp=round(d('qpSum')/f, 1) if f else None, keyframes=d('keyFramesEncoded'), limited_by=q.get('qualityLimitationReason'), size_changes=q.get('qualityLimitationResolutionChanges'), mode=q.get('scalabilityMode')))
        r['windows'].append(win)
    if dump: (W/(spec.replace(':', '_')+'.frames')).write_bytes(got['frames']); r['dump_bytes'] = len(got['frames'])
    return r

if __name__ == '__main__':
    opt = [a for a in sys.argv[2:] if a.startswith('--')]; cases = [a for a in sys.argv[2:] if not a.startswith('--')]
    g = lambda k, d: next((a.split('=')[1] for a in opt if a.startswith(f'--{k}=')), d); dump = '--dump' in opt; secs = float(g('secs', 12)); out = []
    for i, c in enumerate(cases):
        plan = ['send'] if dump else (['rest', 'send'] if (g('order', 'ab') == 'ab') != bool(i % 2) else ['send', 'rest'])
        r = case(c, secs, 7, dump, plan); out.append(r); Path(sys.argv[1]).write_text(json.dumps(out, indent=1)+'\n')
        print(c, r['done'].get('error', ''), 'sandbox', r['renderer_sandboxed'], *[f"| {w['name']} {w['cores']} cores" + ''.join(f" {s['encoder']} {s['size']} {s['fps']}fps {s['encode_ms']}ms {s['kbit']}k qp{s['qp']} {s['limited_by']}" for s in w['streams'] if s['frames']) for w in r['windows']], flush=True)
