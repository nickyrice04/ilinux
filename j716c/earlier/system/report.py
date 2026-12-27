"""Build two offline views from the overnight receipts. No probes or writes."""
from pathlib import Path
from html import escape as esc
from html.parser import HTMLParser
import sys,re
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'checks'))
from archives import need,read,decode,sha,ROOT
REPLAY=decode(read(HERE/'replay.json'))
def evidence(name):
    file=HERE/name
    row=REPLAY[name]
    raw=read(file)
    need(sha(raw)==row['result'] and sha(read(HERE/row['verifier']))==row['source'],'changed evidence '+name)
    return decode(raw)
def results(name):
    return evidence('checks/'+name+'/results.json')
def link(label,url):
    if not url.startswith('#'):
        need((HERE/url).resolve().is_relative_to(ROOT) and (HERE/url).is_file(),url)
    return f'<a href="{esc(url)}">{esc(label)}</a>'
def links(items):
    return '<div class="sources">'+''.join(link(a,b) for a,b in items)+'</div>'
def chart(rows,suffix,digits=1):
    maximum=max(v for _,v in rows)
    out=['<div class="plot">']
    for i,(name,value) in enumerate(rows):
        need(0<=value<=maximum and maximum>0,'chart')
        prior=' class="prior"' if i==0 else ''
        num=f'{value:,.{digits}f}'
        out.append(f'<div{prior}><span>{esc(name)}</span><i aria-hidden="true" style="--w:{100*value/maximum:.4f}%"></i><b>{num} {esc(suffix)}</b></div>')
    return ''.join(out)+'</div>'
def card(label,title,body,items,bar='',note='',color=''):
    return (f'<article class="{color}"><div class="pill">{esc(label)}</div><h3>{esc(title)}</h3>'
        f'<p>{esc(body)}</p>'+bar+(f'<p class="note">{esc(note)}</p>' if note else '')+
        links(items)+'</article>')
def section(name,no,title,items):
    return (f'<section id="{name}"><div class="micro">{esc(no)}</div><h2>{esc(title)}</h2>'
            '<div class="grid">'+''.join(items)+'</div></section>')
def detail(title,body,items):
    return f'<details><summary>{esc(title)}</summary><p>{esc(body)}</p>'+links(items)+'</details>'
def measures():
    b=evidence('energyreview/trial/results.json')
    need(b['complete'] and b['accepted_builds']==90 and b['objects_checked']==3240 and
         b['energy']['B-A']['verdict']=='equal within 1 J per build','build energy')
    a,c=b['arms']['A'],b['arms']['B']
    m=results('startup/mixed')
    need(m['compatible'] and not m['priority_foreground_regression'] and
         m['hashes']==576 and m['foreground_files']==1856,'mixed')
    first,last=(m['summary'][k]['medians'] for k in 'AD')
    second=results('build-input')
    tail=evidence('checks/build-input/tails.json')
    need(second['measured']==32 and second['checked_products']==1504 and
         second['training_included'] is False and len(second['orders'])==8,'C study')
    ctimes=tuple(second['medians'][k]['ms'] for k in 'ABMH')
    need(ctimes[1]==min(ctimes) and all(not second['comparisons'][k]['passes']
         for k in ('A->H','A->M','B->H','B->M','M->H')),'new build decision')
    waits=(tail['ninja']['s']['lone_tail_ms'],tail['libinput']['A']['lone_tail_ms'])
    need(waits[0]>waits[1]>0,'timing explanation')
    g=results('shader')
    need(g['exact_matches_to_vk']==dict(fold=303,shared=303,stock=287),'compiler')
    q=results('history/cpu')
    need(q['checks']==645 and not q['gpu'] and not q['whole_model'],'history')
    q=q['final']['input']
    dock=results('docked')['groups']['open']
    h=results('health')['synthetic']
    w=results('settled')['timings']
    need((w['racing']['installed']['late'],w['racing']['proof']['late'])==(2,0),'handoff')
    col=results('colours/endtoend')['timing']['1918-270-1-2']['arms']
    cp=evidence('tools/transition/result.json')
    need([cp[b]['matching comparisons'] for b in ('25G83','26B123')]==[22,19],'Mac')
    need(results('desktop/bar/carry')['strict']['actions']==84000 and
         results('desktop/bar/carry')['display']==41,'display')
    need(results('movies/final')['survivors']['candidate']==0,'media')
    need(results('consent')['comparisons']['ask']['other']==0,'picker')
    k=results('keymap/edges')['trials']
    need(k['7']['ordered']==48 and k['7']['wrong']==0,'keyboard')
    hs=results('headset')['ranges']
    need([sum(x['detected'] for x in hs[k].values()) for k in ('stock','playback','pinned')]==[12,0,0],'sound')
    return dict(ctimes=ctimes,waits=waits,launch=(first['interpreter_ms'],last['interpreter_ms']),
        same_build=(first['build_ms']/1000,last['build_ms']/1000),
        build=(a['seconds'],c['seconds']),memory=(a['peak_mib'],c['peak_mib']),
        window=(a['raw'],c['raw']),shader=tuple(g['thread']['median_us'][:2]),
        history=(q['recorded_policy']['wall_ms'],q['best']['wall_ms']),
        dock=tuple(dock[k]['complete_cpu_mean_ms'] for k in ('stock','proof')),
        check=tuple(h[k]['wall_ms'] for k in ('today','combined')),
        handoff=tuple(w['cold'][k]['mean_ms'] for k in ('installed','proof')),
        color=tuple(col[k]['wall']['median_ms'] for k in ('stock','direct_neon')))
def plot(data,key,suffix,digits=1,labels=('Current','Candidate')):
    return chart(list(zip(labels,data[key],strict=True)),suffix,digits)
def full(data):
    def graph(*args):return plot(data,*args)
    def lab(name):return 'checks/'+name+'/README.md'
    css=read(HERE/'report.css').decode()
    need('url(' not in css and '@import' not in css,'style')
    opening=f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Eyelinux · M5 Max system review · December 22</title>
<style>{css}</style></head>
<body><header id="top"><div class="brand">
<svg aria-hidden="true" width="32" height="27" viewBox="0 0 36 28" fill="none"><path d="M2 14Q18 -7 34 14Q18 35 2 14Z" stroke="currentColor" stroke-width="2.6"/><circle cx="18" cy="14" r="6.5" fill="currentColor"/><circle cx="20" cy="11.6" r="2" fill="var(--base)"/></svg>
Eyelinux</div><div class="time">Dec 22, 2026 · M5 Max</div></header><main>
<nav aria-label="Report">{''.join(link(t,'#'+p) for p,t in [('choices','Builds'),('daily','Daily use'),('graphics','Graphics'),('assistant','Local AI'),('mac','Apple comparison'),('review','Next tests')])}</nav>
<div class="hero"><div class="micro">Build 58 &nbsp; / &nbsp; System review</div>
<h1>Faster starts while a build is running</h1>
<p>Two changes worked together in the CPU lab. Reusing checked Python code shortened the foreground task. Starting long dependencies earlier finished the background build sooner. The working desktop is unchanged.</p></div>
<div class="smallgrid" aria-label="Combined CPU experiment">
<div><b>{data['launch'][0]-data['launch'][1]:.0f} ms</b><span>less time in the Python test</span></div>
<div><b>{100*(1-data['same_build'][1]/data['same_build'][0]):.1f}%</b><span>shorter median build</span></div>
<div><b>576 / 576</b><span>build files matched</span></div></div>
<p class="note">Medians from four balanced blocks with both tasks running. This covers a portion of Blender startup. Its window, rendering and add-ons stayed closed.</p>
<aside class="callout"><svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9.5"/><path d="M12 6v7m0 3v2"/></svg><p><strong>Stay on 58 and shut down before packing.</strong> Sleep recovery is unresolved. Hold off on boot, driver, media and power changes. The first useful check is a side-by-side health snapshot on the current system.</p></aside>'''
    builds=section('choices','01 · Throughput and energy','What changed under load',[
        card('Combined test · CPU','Opening Python code during a build',
            'The loader read 114 startup scripts and two keymap scripts using the same Python library as the packaged Blender. In the cached version no script needed recompilation.',
            [('Combined test',lab('startup/mixed')),('Recovery tests',lab('startup/recovery'))],
            graph('launch','ms',1,('Source','Cached')),
            'Includes starting and closing a small interpreter. Both measurements used warm private storage. Neither started Blender.'),
        card('Combined test · CPU','Finishing the build in the background',
            'The same project used the same twelve eligible CPUs in both cases. The candidate gave eight jobs advance timing information. All 36 output files matched in every run.',
            [('All four cases',lab('startup/mixed')),('Ordinary Ninja pool',lab('cachebuild/hints/peaks'))],
            graph('same_build','s',3,('Usual, 12','Ordered, 8')),
            'The Python task changed too. The full comparison separates both effects. Active compiler caches can reverse the ordering advantage.'),
        card('Separate energy test · 90 builds','Fewer jobs helped only with better order',
            'With no foreground probe, ordering the long dependency chains first cut time by 15.1% and mean peak memory by 6.3%. Reducing the job count alone slowed the build.',
            [('Timing and peaks','energyreview/trial/README.md'),('Cache counterexample',lab('cachebuild'))],
            chart([('Usual, 12',data['build'][0]),('Usual, 8',evidence('energyreview/trial/results.json')['arms']['S']['seconds']),('Ordered, 8',data['build'][1])],'s',3),
            'Clean builds of one C++ project on AC, with the Balanced profile. Keep the general build command unchanged.'),
        card('Same energy test · system meter','No demonstrated energy saving',
            'The readings cover five builds and the following idle time in equal windows. The difference fits the chosen equivalence margin of one joule per build.',
            [('Protocol','energyreview/PROTOCOL.md'),('Meter relationship','../efficiency/meter/README.md')],
            graph('window','J',2,('Usual, 12','Ordered, 8')),
            'The two reported power readings are related. This result says nothing about unplugged battery life or relative macOS efficiency.','model'),
        card('Second project · 32 builds','Twelve ordinary jobs win on C code',
            'On the libinput test project, starting slow jobs first saved time at eight slots but also raised peak memory. Twelve jobs in ordinary order finished fastest. All 1,504 output checks matched.',
            [('Input library',lab('build-input')),('Test design','checks/build-input/PLAN.md')],
            graph('ctimes','ms',1,('Usual, 8','Usual, 12','Sorted, 8','Timed, 8')),
            'Medians across eight blocks. Sorted puts slow commands first in the file. Timed asks Ninja to use a separate set of compiler timings.'),
        card('Recorded commands · eight jobs','How much time can a new order recover?',
            'Under ordinary scheduling, one last command ran alone before the final link. That delay was much larger in the C++ project. Changing the order helped most where it shortened that wait.',
            [('Command timing',lab('build-input')),('C++ measurements',lab('cachebuild/hints/peaks'))],
            graph('waits','ms',1,('Ninja C++','libinput C')),
            'Median time with one remaining command. This measures the build queue. CPU frequency and the work done on other cores may differ.','model')])

    daily=section('daily','02 · Daily use','Less waiting, fewer surprises',[
        card('Real scripts · simulated dock','Checking a connected display',
            'The revised watcher checks applied scale and the lid service before skipping a full refresh. It kept the same two-second interval and fell back on malformed replies.',
            [('Dock checks',lab('docked')),('Battery plan','panel/CONTRACT.md')],
            graph('dock','ms',1),'Mean CPU time per open-lid poll. A laptop with no external display may save nothing.'),
        card('Private files · timed verification','Checking the installation once',
            'The checker reused a verified file set within one run. It repeated the full check when identity was missing or changed. The live file list suggests 7.26 GB less hashing.',
            [('Compare devices',lab('health/preview')),('Checker',lab('health')),('Paired release',lab('release'))],
            graph('check','ms',1),'Median on 128 generated files, 48 MiB read versus 16 MiB. Actual elapsed time on the full installation remains unknown.'),
        card('Compiled desktop code · replay','Keeping full screen and the right layout',
            'Window transfers passed 50 of 50 named cases, up from 14 with the installed rules. One cross-display check remains open. The revised keyboard code sent all 48 layout changes in the correct order.',
            [('Window transfer',lab('desktop/bar/carry')),('Keyboard',lab('keymap/edges')),('Rollback',lab('desktop/revision'))],
            note='The replay covered 84,000 actions. It could miss a visible flash. A complete compositor test still needs a private session.',color='model'),
        card('Private audio · synthetic windows','Preventing surprise output',
            'When a simulated headset disappeared for 60–300 ms, a test tone reached the alternate output 12 times in 12 trials. A short playback hold prevented all 12. In another test, asking again for a missing shared window stopped five wrong-window choices.',
            [('Audio routing',lab('headset')),('Screen sharing',lab('consent'))],
            note='The audio devices were software sinks. The picker used compiled code with simulated windows. Neither change is installed.',color='model')])
    graphics=section('graphics','03 · Creative work','Where graphics and media improved',[
        card('CPU shader compilation','Matching the Vulkan result',
            'A small OpenGL compiler change moved the coverage operation ahead of color access. Its output matched the Vulkan path for 303 of 303 cases, up from 287.',
            [('Compiler data',lab('shader')),('23 source variants',lab('glcompile'))],
            graph('shader','µs',0),'Median thread time for the 16 affected endings. Keep Zink available. Pixel and frame-rate comparisons need the GPU.'),
        card('CPU filter · generated input','Converting color in a smaller pass',
            'A combined lookup and ARM vector pass matched the checked output. Across the media tests a separate shutdown change left zero of five mock writers running.',
            [('Filter slices',lab('colours/endtoend')),('Save and stop',lab('movies/final'))],
            graph('color','ms',2),'One 1,918 × 270 filter case. The time for a whole export is unknown. Check its bottleneck before rebuilding FFmpeg.')])
    assistant=section('assistant','04 · Local assistance','Where a reply can start sooner',[
        card('CPU with simulated demand','Waiting for power limits to settle',
            'A newly started provider can use proof that the governor has completed a cycle. With a stable request the delay roughly halved. In eight scripted races the candidate admitted no job ahead of a late rise.',
            [('Protocol and timing',lab('settled'))],
            graph('handoff','ms',1),'Mean of eight cold admissions. Real thermal actions were simulated. No limit, clock or service was changed.'),
        card('CPU MLX · one layer','Reusing more of the prompt',
            'Keeping a middle segment allowed some cache updates to reuse rows without copying. The two leading schedules preserved the checked BF16 values. Both deserve a guarded comparison.',
            [('History',lab('history')),('Selector',lab('selector')),('Earlier Qwen test','../efficiency/million/review.json')],
            graph('history','ms',1,('Original','Three parts')),
            '33,281 positions plus six updates, after the first 16K. This only times history work. DSH stays at 32,768. One million positions were sampled in selected rows only.')])
    source='<section id="mac"><div class="micro">05 · Apple comparison</div><h2>What the Mac evidence can answer</h2>'
    source+=detail('Can we compare the systems without copying macOS?',
            'Yes for these driver questions. The local references cover two matching hardware targets, macOS 26.6.2 and 27.2. The first aligns with the earlier Mac benchmark. Both express CPU cluster preferences for a group of threads. The running policy and actual core choices remain unmeasured. Letting Linux builds spread to more cores cost foreground time, so the ordering experiment retained the existing CPU mask.',
            [('Two builds','tools/transition/README.md'),('Mac inventory','../mac-reference/README.md'),('CPU policies','qos/README.md')])
    source+=detail('Does the Neural Engine result in the video apply here?',
            'The creator reported 220 seconds versus 628 for 30 summaries on a modified M3 Air. It was a different model and a different task. Our Linux simulation showed that calling the accelerator for tiny pieces can lose to the CPU. Test a small compatible summarizer in larger blocks after the device is qualified.',
            [('Video review','video-review/README.md'),('Simulation','neural/tiles/README.md'),('Device prerequisites','accelerator/README.md')])
    source+=detail('Why keep 120 Hz and the current power settings?',
            'There is no matched battery comparison. Prior Linux measurements linked visible motion to substantial power use. The private video lab also had clock drift. A controlled check on the panel can separate false timestamps from genuine late frames before we change display policy.',
            [('Panel power','panel/README.md'),('Virtual display','webtiming/clock/README.md'),('Frame timing',lab('panel'))])
    source+=detail('Is this system already faster or cooler than macOS?',
            'We cannot make that claim. An earlier Mac run used High Power and the Linux profile was missing. Fan silence alone cannot measure GPU utilization. Compare the same foreground task, background work, power mode, output and recovery window before ranking the two systems.',
            [('Earlier accounting','../latency/power-audit/README.md'),('Fan readings','../latency/fan-audit/README.md'),('System comparison','CROSSCHECK.md')])+'</section>'
    finish='''<section id="review"><div class="micro">06 · With the owner present</div>
<h2>What to check first</h2>
<ol><li><strong>Stay on build 58.</strong> Compare both checks on one device sample, including the microphone setup links. Then compare the snapshots and time verification on the same installation. The tested window and checker belong together.</li>
<li><strong>Measure a real launch.</strong> Alternate the same Blender project with and without its staged cache. Measure time to the first useful frame. Check restore before proceeding to the next change.</li>
<li><strong>Keep device tests separate.</strong> The panel reservation extends to noon Eastern. Rehearse with no window before a visible trial. Sleep, the microphone package transition, live graphics, model and media work need their own checks.</li></ol>'''
    finish+=links([('Decision guide','NEXT.md'),('Evidence index','README.md'),('Checks and exceptions','VERIFY.md'),('Engineering log','TRACKER.md')])
    return opening+builds+daily+graphics+assistant+source+finish+'''</section></main>
<footer><p>Local lab report · December 22, 2026 · MacBook Pro 16-inch · J716c · No live installation changes. <a href="#top">Back to top</a></p></footer></body></html>'''

def inline(data):
    # Separate, complete Orca view. It does not depend on rendering relative links.
    css="""
*{box-sizing:border-box}body{margin:0;background:var(--background,#fff);color:var(--foreground,#1d2930);font:14px/1.45 var(--font-sans,system-ui),sans-serif}
h2,p{margin:0}h2{font-size:15px;font-weight:660;line-height:1.32;letter-spacing:-.015em}
section{display:grid;gap:15px;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr))}
article{border-block-start:1px solid var(--border,#c9d1d2);padding:13px 0 0;min-width:0}
small{display:block;color:var(--muted-foreground,#576369);line-height:1.45;font-size:12px;margin-top:7px}
.plot{margin:12px 0 5px;display:grid;gap:8px}
.plot>div{display:grid;grid-template-columns:6.2em minmax(8px,1fr) 5.7em;gap:8px;align-items:center;line-height:1.15;font-size:13px}
.plot i{background:var(--muted,#e9eef0);border-radius:3px;height:10px;overflow:hidden}
.plot i:before{display:block;content:'';height:100%;width:var(--w);background:var(--chart-2,#087654);border-radius:3px}
.plot .prior i:before{background:var(--chart-1,#486bb5)}
.plot b{font-weight:650;font-variant-numeric:tabular-nums;text-align:right}
summary{font-weight:610;cursor:pointer;border-top:1px solid var(--border,#c9d1d2);padding:11px 0}
details{margin-top:15px}details p{margin:0 0 9px;font-size:13px}
summary:focus-visible{outline:2px solid var(--ring,#4052af)}
@media(max-width:280px){.plot>div{gap:4px;font-size:12px;grid-template-columns:5.75em minmax(7px,1fr) 5.7em}}
"""
    def tile(title,key,unit,digits,labels,legend):
        return ('<article><h2>'+esc(title)+'</h2>'+plot(data,key,unit,digits,labels)
                +'<small>'+esc(legend)+'</small></article>')
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Two tasks running together</title><style>{css}</style></head><body><section>'+
        tile('Foreground Python work','launch','ms',1,('Source','Cached'),
             'Blender’s Python library loaded 116 files. Includes interpreter startup and exit. Blender itself stayed closed.')+
        tile('Background build','same_build','s',3,('Usual, 12','Ordered, 8'),
             'Same four blocks. Eight jobs started the longest dependencies early. All 576 build files matched.')+
        '</section><details><summary>Did that also save energy?</summary><p>A separate 90-build trial measured system energy in equal windows of five builds each, including idle time.</p>'+
        plot(data,'window','J',2,('Usual, 12','Ordered, 8'))+
        '<p>The difference fell within the chosen margin of 1 joule per build. No energy saving was established.</p></details>'+
        '<details><summary>Would eight jobs always be faster?</summary>'+
        '<p>On the C project, twelve ordinary jobs finished first in all eight blocks. They used about 70 MiB more peak memory than eight jobs with a timing file.</p>'+
        plot(data,'ctimes','ms',1,('Usual, 8','Usual, 12','Sorted, 8','Timed, 8'))+
        '<small>32 clean libinput builds. Sorted lists the expensive commands first. Timed gives the scheduler the same measurements. Both helped at eight jobs.</small></details></body></html>')
class Review(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags=[]
        self.ids=set()
        self.links=[]
        self.charts=0
    def handle_starttag(self,tag,attrs):
        need(tag not in ('script','iframe','object','embed','img','link','form','audio','video'),'external resource')
        if tag not in ('meta','hr','br'):self.tags.append(tag)
        for k,v in attrs:
            need(not k.startswith('on') and k!='src','active element')
            if k=='id':
                need(v and v not in self.ids,'duplicate id')
                self.ids.add(v)
            if k=='href':self.links.append(v)
            if k=='style':
                m=re.fullmatch(r'--w:(\d+\.\d+)%',v)
                need(m and 0<=float(m[1])<=100,'bar width')
                self.charts+=1
    def handle_endtag(self,tag):
        need(self.tags and self.tags.pop()==tag,'tag '+tag)
def verify(s,small):
    p=Review()
    p.feed(s)
    p.close()
    need(not p.tags and p.charts==(10 if small else 27) and len(s.encode())<512000,'report')
    need(not small or not p.links,'phone links')
    for u in p.links:
        if u.startswith('#'):need(u[1:] in p.ids,'anchor')
        else:link('',u)
    return s
if __name__=='__main__':
    need(sys.argv[1:] in ([],['--inline']),'usage')
    little=bool(sys.argv[1:])
    print(verify((inline if little else full)(measures()),little))
