#!/usr/bin/python3 -IBS
"""What the device check says about audio, on made-up sound cards held in memory.

  test_healthcards.py           run the tests
  test_healthcards.py --table   print the comparison used in README.md

Sources are read once at the start. After that a process, or opening or listing any file, fails the run.
"""
import contextlib,copy,io,json,os,sys,types,unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0,str(Path(__file__).resolve().parent))
import load

TODAY=load.read('eyelinux/src/health.py')
COMBINED=load.patched(TODAY,load.read('system/releaseaudit/combined.patch'),load.HEALTH)
PATCH=load.read('system/healthcards/healthcards.patch')
NEW=load.patched(COMBINED,PATCH,load.HEALTH)

def swap(text,old,new):
    if text.count(old)!=1:raise ValueError('unexpected source near '+old[:40])
    return text.replace(old,new)
# The same change, but an unconfirmed microphone is only a note and the check passes.
NOTE=swap(NEW,"    missing=[MIC_UNKNOWN if ok is None else 'Device check failed — '+key\n"
              "             for key,ok in status.items() if not ok]\n",
              "    missing=['Device check failed — '+key for key,ok in status.items() if ok is False]\n")
VARIANTS={'today':TODAY,'combined':COMBINED,
          'health.diff':load.patched(COMBINED,load.read('system/audiochange/candidate/health.diff'),load.HEALTH),
          'note only':NOTE,'candidate':NEW}
H={name:load.module(text) for name,text in VARIANTS.items()}
READY=load.module(load.read('ane/devices/readiness.py'),'readiness')
SAVED58=json.loads(load.read('ane/evidence/devices/readiness-live-20261221T024225.json'))
LOOKUPS=json.loads(load.read('system/micpath/transition/evidence/results.json'))['lookups']
WINDOW=load.read('eyelinux/src/backend.cpp'),load.read('eyelinux/src/Catalog.qml')
FILTER=load.module(load.read('ane/devices/m2m-rule/m2m_rule.py'),'m2m_rule')
# The project's own tests, as the release audit updates them.
PROJECT=load.patched(load.read('eyelinux/tests/test_deploy.py'),load.read('system/releaseaudit/combined.patch'),
                     'summit/eyelinux/tests/test_deploy.py')

LOCKED=False
def guard(event,args):
    if LOCKED and event in ('open','os.listdir','os.scandir','subprocess.Popen','os.system','os.exec','os.posix_spawn',
                            'os.fork','socket.connect'):
        raise AssertionError('not allowed in this test: '+event)
sys.addaudithook(guard)

SPEAKER,OLD,MIC=('AppleJ716','snd-soc-macaudio'),('AppleJ716HPAI','snd_soc_t8152_aop_audio'),('AppleJ716Mic','snd_soc_t8152_aop_audio')
GENERIC='Device check failed — audio'

class Memory(READY.Root):
    """readiness.py's own reader, over a dict of file texts and link targets."""
    def __init__(self,files,links):self.files,self.links=files,links
    def read(self,rel,default=None):return self.files.get(rel,default)
    def ls(self,rel):return sorted({p[len(rel)+1:].split('/')[0] for p in [*self.files,*self.links] if p.startswith(rel+'/')})
    def link_name(self,rel):return self.links.get(rel)

def rows(cards):
    """The sound card rows the real readiness.py reports for these cards."""
    files={f'sys/class/sound/card{i}/id':name for i,(name,_) in enumerate(cards)}
    links={f'sys/class/sound/card{i}/device/driver':driver for i,(_,driver) in enumerate(cards) if driver}
    return READY.onboard_report(Memory(files,links))['sound_cards']

def report(*cards):
    """The report saved on this Mac under 58, with other sound cards."""
    m=copy.deepcopy(SAVED58);m['onboard']['sound_cards']=rows(cards);return m

def run(h,m,*args):
    """The real main(). Only the helper process, power readings and saved app list are replaced."""
    stock=lambda full:dict(kernel='test',full=full,verified=['stock'] if full else [],failures=[],notes=[])
    out=io.StringIO()
    fakes=dict(original=stock,run=lambda *a,**k:json.dumps(m),check_reference=lambda info:None,
               headroom=lambda:dict(attention={},unknown={}),desktop_state=lambda:None,
               extra=lambda:iter([(h.DEVICE_CHECK,'ane/devices/readiness.py',())]))
    with contextlib.ExitStack() as stack:
        for name,fake in fakes.items():
            if hasattr(h,name):stack.enter_context(mock.patch.object(h,name,fake))
        stack.enter_context(mock.patch.object(sys,'argv',['eyelinux-health',*args]))
        stack.enter_context(mock.patch.object(h.os,'umask'))
        stack.enter_context(contextlib.redirect_stdout(out))
        code=h.main()
    return code,json.loads(out.getvalue()) if '--json' in args else out.getvalue()

def window(info):
    """backend.cpp keeps only true or false. Catalog.qml shows a missing value as Unknown."""
    value=info['devices'].get('audio')
    return {True:'Detected',False:'Unavailable'}[value] if isinstance(value,bool) else 'Unknown'

# Kernel, package, what the microphone does, and the cards. False means apps get no usable microphone.
CASES={
    '58, any package, set up':(True,(OLD,SPEAKER)),
    '58, any package, setup failed':(False,(OLD,SPEAKER)),
    '79, package -20':(False,(MIC,SPEAKER)),
    '79, package -23 or later, set up':(True,(MIC,SPEAKER)),
    '79, package -23 or later, setup failed':(False,(MIC,SPEAKER)),
    'no microphone card':(False,(SPEAKER,)),
    'microphone card without driver, 58':(False,(('AppleJ716HPAI',None),SPEAKER)),
    'microphone card without driver, 79':(False,(('AppleJ716Mic',None),SPEAKER)),
}
# No speakers either way, so the check must fail whatever the microphone does.
BROKEN={
    'no cards':(),
    'no speaker card, 58':(OLD,),
    'no speaker card, 79':(MIC,),
    'speaker card without driver, 58':(OLD,('AppleJ716',None)),
    'speaker card without driver, 79':(MIC,('AppleJ716',None)),
    'neither card has a driver':(('AppleJ716Mic',None),('AppleJ716',None)),
    'another Mac model':(('AppleJ714Mic','x'),('AppleJ714','x')),
}
NEAR=('AppleJ716AOP','AppleJ716Mics','appleJ716mic','AppleJ716Mic ','AppleJ716MicX','J716Mic')

def problems(h):
    """Every way this version breaks the rules below. Empty for a good one."""
    bad=[]
    def expect(name,cards,audio,failures):
        m=report(*cards);status=h.summarize(m)
        if status['audio'] is not audio:bad.append((name,status['audio']))
        elif h.driver_problems(m,status)!=failures:bad.append((name,'reason'))
    unknown=[getattr(h,'MIC_UNKNOWN','')]
    for name,(_,cards) in CASES.items():
        if cards==(OLD,SPEAKER):expect(name,cards,True,[])
        elif cards==(MIC,SPEAKER):expect(name,cards,None,unknown)
        else:expect(name,cards,False,[GENERIC])
    for name,cards in BROKEN.items():expect(name,cards,False,[GENERIC])
    for name in NEAR:expect(name,((name,'x'),SPEAKER),False,[GENERIC])
    expect('both names',(OLD,MIC,SPEAKER),True,[])
    expect('old name has no driver, new one does',(('AppleJ716HPAI',None),MIC,SPEAKER),None,unknown)
    return bad

class Cards(unittest.TestCase):
    def test_candidate(self):
        self.assertEqual(problems(H['candidate']),[])

    def test_saved_58_report(self):
        for name,h in H.items():
            with self.subTest(name):
                self.assertEqual(rows((OLD,SPEAKER)),SAVED58['onboard']['sound_cards'])
                self.assertEqual(set(h.summarize(SAVED58).values()),{True})
                self.assertEqual(run(h,SAVED58,'--snapshot','--json')[0],0)

    def test_claim_matches_lookup_code(self):
        """True only if every studied package finds the card. The note names the first that finds the new one."""
        audio=H['candidate'].summarize
        for kernel,mic in ('kernel 58',OLD),('kernel 71 and later',MIC):
            found={version:hit[kernel] for version,hit in LOOKUPS.items()}
            self.assertEqual(audio(report(mic,SPEAKER))['audio'],True if all(found.values()) else None)
        self.assertEqual({v for v,hit in LOOKUPS.items() if hit['kernel 71 and later'] is None},{'-20 (installed)'})
        self.assertEqual([v for v in LOOKUPS if v!='-20 (installed)'][0],'-23')
        self.assertIn('alpha.2-23 or later',H['candidate'].MIC_UNKNOWN)

    def test_never_newly_passes(self):
        """Nothing that fails today passes with the candidate, and nothing that passes today fails."""
        for name,cards in {**{k:c for k,(_,c) in CASES.items()},**BROKEN,**{n:((n,'x'),SPEAKER) for n in NEAR}}.items():
            for args in ('--snapshot','--json'),('--verify','--json'):
                with self.subTest(name,args=args):
                    codes={v:run(H[v],report(*cards),*args)[0] for v in ('today','combined','candidate')}
                    self.assertEqual(len(set(codes.values())),1,codes)

    def test_old_kernel_unchanged(self):
        for args in ('--snapshot','--json'),('--verify','--json'):
            self.assertEqual(run(H['candidate'],report(OLD,SPEAKER),*args),run(H['combined'],report(OLD,SPEAKER),*args))

    def test_new_name_outputs(self):
        h=H['candidate'];m=report(MIC,SPEAKER)
        code,info=run(h,m,'--snapshot','--json')
        self.assertEqual((code,info['devices']['audio'],info['devices_ready'],info['failures']),(1,None,False,[h.MIC_UNKNOWN]))
        self.assertEqual(window(info),'Unknown')
        code,info=run(h,m,'--verify','--json')
        self.assertEqual(code,1)
        self.assertNotIn(h.DEVICE_CHECK,info['verified'])
        self.assertEqual(info['failures'],[h.DEVICE_CHECK+' — ane/devices/readiness.py ',h.MIC_UNKNOWN])
        code,text=run(h,m,'--snapshot')
        self.assertEqual((code,text.count('FAIL'),'FAIL '+h.MIC_UNKNOWN in text,'OK  audio' in text),(1,1,True,False))

    def test_text_says_drivers(self):
        lines=run(H['candidate'],SAVED58,'--snapshot')[1].splitlines()
        self.assertEqual(lines,[f' OK  {k} drivers' for k in ('camera','audio','ports','dwc3','acio','wifi','bluetooth')])

    def test_other_failures_kept(self):
        """An unconfirmed microphone doesn't hide another device, or the helper's own verdict."""
        h=H['candidate'];m=report(MIC,SPEAKER)
        m['onboard']['wifi']=[];m['camera']['ready']=False;m['usb']['typec_ports'].pop()
        got=run(h,m,'--snapshot','--json')[1]['failures']
        self.assertEqual(sorted(got),sorted([h.MIC_UNKNOWN]+['Device check failed — '+k for k in ('camera','ports','wifi')]))
        m=report(OLD,SPEAKER);m['verdict']='issues'
        self.assertEqual(run(h,m,'--snapshot','--json')[1]['failures'],['Device readiness check failed.'])
        m['onboard'].pop('sound_cards')
        self.assertEqual(run(h,m,'--snapshot','--json')[1]['failures'],['Device information unavailable.'])

    def test_ports_include_magsafe(self):
        """Four port controllers, three of them USB-C. Losing any one still fails, so the test needs no change."""
        self.assertEqual(len(SAVED58['usb']['typec_ports']),4)
        for i in range(4):
            m=copy.deepcopy(SAVED58);m['usb']['typec_ports'][i]['driver']=None
            for h in H.values():self.assertIs(h.summarize(m)['ports'],False)

    def test_window_rules(self):
        self.assertIn('if (d.value(key).isBool()) devices[key]=d.value(key).toBool();',WINDOW[0])
        self.assertIn('present === undefined ? qsTr("Unknown")',WINDOW[1])

    def test_breakages_caught(self):
        both="mic='AppleJ716HPAI' in cards or (None if 'AppleJ716Mic' in cards else False)"
        for name,old,new in [
                ('new name counts as working',both,"mic=bool(cards&{'AppleJ716HPAI','AppleJ716Mic'})"),
                ('new name ignored',both,"mic='AppleJ716HPAI' in cards"),
                ('missing card is only unknown',both,"mic='AppleJ716HPAI' in cards or None"),
                ('loose name match',both,"mic='AppleJ716HPAI' in cards or (None if any('Mic' in str(c) for c in cards) else False)"),
                ('driver not needed',"onboard['sound_cards'] if e['driver']}","onboard['sound_cards']}"),
                ('speaker card not needed',"audio='AppleJ716' in cards and mic","audio=mic"),
                ('reason lost',"MIC_UNKNOWN if ok is None else 'Device check failed — '+key","'Device check failed — '+key"),
                ('unknown passes',"for key,ok in status.items() if not ok]","for key,ok in status.items() if ok is False]")]:
            with self.subTest(name):self.assertNotEqual(problems(load.module(swap(NEW,old,new))),[])

    def test_project_device_tests(self):
        for version in ('combined','candidate'):
            before=sys.path[:]
            with mock.patch.dict(sys.modules,health=H[version],deploy=types.ModuleType('deploy')):
                m=load.module(PROJECT,'project',str(load.SUMMIT/'eyelinux/tests/test_deploy.py'))
            sys.path[:]=before
            m.tempfile=types.SimpleNamespace(TemporaryDirectory=lambda:types.SimpleNamespace(name='/nonexistent',cleanup=lambda:None))
            for name in ('test_snapshot','test_snapshot_exit_and_privacy','test_late_device_loss','test_drivers'):
                with self.subTest(name,version=version):
                    result=unittest.TestResult();m.Health(name).run(result)
                    self.assertEqual((result.testsRun,result.failures+result.errors),(1,[]))

    def test_full_check_already_compares_links(self):
        """m2m_rule.py verify, the 'Camera engine filter' row, fails once the microphone's links are gone."""
        conf='.config/wireplumber/wireplumber.conf.d/'
        link=lambda name,digest='a':dict(kind='link',link='/run/speakerguardd-graph/'+name,sha256=digest)
        before={conf+'59-sgv2-raw.conf':link('raw'),conf+'61-sgv2-mic-j716.conf':link('mic')}
        class Rule(str):
            def is_symlink(self):return False
            def is_file(self):return True
        def verdict(now):
            with contextlib.ExitStack() as stack:
                for name,fake in dict(load_state=lambda p:dict(guarded=before,rule_sha256=FILTER.RULE_SHA256,disabled_at_install=[]),
                                      state_target=lambda p,s:Rule('rule'),sha256=lambda f:FILTER.RULE_SHA256,snapshot=lambda p:dict(now),
                                      video_nodes=lambda p:[],node_problems=lambda n:[],dropins=lambda p:[]).items():
                    stack.enter_context(mock.patch.object(FILTER,name,fake))
                stack.enter_context(mock.patch.object(FILTER.os.path,'lexists',lambda p:True))
                rep=FILTER.verify(None)
            return [(p['id'],p['detail'].split()[0].rsplit('/')[-1]) for p in rep['problems']]
        self.assertEqual(verdict(before),[])
        self.assertEqual(verdict({**before,conf+'61-sgv2-mic-j716.conf':link('mic','new package')}),[])
        self.assertEqual(verdict({conf+'59-sgv2-raw.conf':link('raw')}),[('guarded_file_removed','61-sgv2-mic-j716.conf')])

    def test_patch_scope(self):
        """Only health.py, and it reverses exactly."""
        self.assertEqual([l for l in PATCH.splitlines() if l.startswith('+++')],['+++ b/'+load.HEALTH])
        flip={'+':'-','-':'+'}
        lines=[]
        for l in PATCH.splitlines(True):
            if l.startswith('@@'):
                a,b=l.split()[1:3];l=l.replace(f'{a} {b}',f'-{b[1:]} +{a[1:]}')
            elif not l.startswith(('---','+++')):l=flip.get(l[0],l[0])+l[1:]
            lines.append(l)
        self.assertEqual(load.patched(NEW,''.join(lines),load.HEALTH),COMBINED)

    def test_guard(self):
        with self.assertRaises(AssertionError):open('/dev/null')

def table():
    names=('today','health.diff','note only','candidate')
    print('Kernel and package | usable microphone |',' | '.join(names))
    for name,(works,cards) in CASES.items():
        cells=[]
        for v in names:
            code,info=run(H[v],report(*cards),'--snapshot','--json')
            cells.append(f"{window(info)}, exit {code}")
        print(name,'|','yes' if works else 'no','|',' | '.join(cells))

if __name__=='__main__':
    LOCKED=True
    if sys.argv[1:]==['--table']:table()
    else:unittest.main(verbosity=2)
