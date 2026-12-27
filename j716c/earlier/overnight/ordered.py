"""Audit the change to one CPU benchmark and compare fixed-duration and fixed-work costs."""
from pathlib import Path
from statistics import median
import json,os,sys,shlex,math
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import guard as g
from guard import need,RAW,LOG
import windows,series_report
from experiments import digest
from review import validated,periods

def check_build():
    record,=[r for r in windows.read(RAW/'v1-vector/events.jsonl') if r['event']=='variants']
    def flags(name):
        path=LOG/'pace'/name
        return shlex.split((path/'pace.options').read_text().replace(str(path)+'/','@/'))
    flags_b=flags('ordered')
    flags_b.remove('-fno-loop-interchange')
    need(flags_b==flags('reference'),'compiler flags')
    need(record['source']==digest(g.MATCH/'pace.c') and record['variant']=='ordered' and
         record['variants']['A']==digest(LOG/'pace/reference/pace')==digest(g.ROOT/'build/match/bin/pace') and
         record['variants']['B']==digest(LOG/'pace/ordered/pace'),'wrong build')
    return dict(source=record['source'],reference=record['variants']['A'],ordered=record['variants']['B'])

def fixed(name):
    actual,ref=validated(RAW/name)
    rows=[]
    for i in range(1,5):
        for policy in ('default','background'):
            r=windows.read(RAW/name/f'{policy}-{i}.out')
            need(r[-1]=={'event':'complete','checksum':17465344} and
                 r[-2]['blocks']==131072 and r[0]['mode']==policy,'different checksum or job')
            rows.append(r[-2]['elapsed_ns']/1e6)
    result={}
    for a,key in enumerate(('default','background')):
        for system,source in [('measured',actual),('mac',ref)]:
            m=source['metrics']
            values={k:m[key+' '+k]['median'] for k in
                    ('512 blocks','131072 blocks','system with 6s tail','system over 15s')}
            if system=='measured':need(math.isclose(median(rows[a::2]),values['131072 blocks'],rel_tol=1e-5),'time mismatch')
            result[key+'-'+system]=values
    return result

def rate(name,plan):
    label=name+'-'+plan
    folder=RAW/label
    actual,ref=validated(folder)
    s=series_report.aggregate(folder)
    need(s['workers']==1 and s['plan']==plan and len(s['periods'])==30,'incomplete')
    total=s['totals']
    rows=s['periods']
    def stat(series):
        return {k:series['metrics'][k]['median'] for k in ('worker','worker_efficiency')}
    vals=stat(actual)
    missing=[]
    for i,r in enumerate(rows):
        msgs=windows.read(folder/f'work-{i+1:02}.out')
        header,done=msgs[0],msgs[-1]
        need(header['cpu_checks']==windows.read(RAW/'v1-vector/A-1.out')[0]['cpu_checks'] and
             done['blocks']==r['blocks'] and done['miss']==r['late'],'changed output or count')
        if r['late'] or r['skipped']:missing.append(i+1)
    need(total['blocks']==sum(r['blocks'] for r in rows) and
         math.isclose(vals['worker_efficiency'],total['blocks']/total['cycle_system_J'],rel_tol=1.e-5),
         'work/energy mismatch')
    rates=[r['blocks_s'] for r in rows]
    return dict(timing=periods(plan,rows),linux=vals,mac=stat(ref),
                first_five=median(rates[:5]),last_five=median(rates[-5:]),blocks=total['blocks'],
                late_or_skipped_in=missing,chains=total['chains'],energy=total['cycle_system_J'])
def main():
    build=check_build()
    summary=dict(build=build)
    for plan in ('fixed','cpu','mixed'):
        # v3-mixed was cancelled when the desktop became active. Never splice sessions.
        selected='v4' if plan=='mixed' else 'v3'
        log=LOG/f'{selected}-{plan}.log'
        need(('Explicit build ordered '+build['ordered']) in log.read_text().splitlines(),'unverified '+plan)
        if plan=='fixed':
            summary[plan]={x:fixed(x+'-fixed') for x in ('a1','v3')}
            continue
        old,new=[rate(k,plan) for k in ('e1',selected)]
        need(old['mac']==new['mac'],'different reference')
        comp={k:new['linux'][k]/v for k,v in old['linux'].items()}
        mac={k:new['linux'][k]/v for k,v in new['mac'].items()}
        summary[plan]=dict(reference=old,ordered=new,source=selected+'-'+plan,change=comp,ratio_to_mac=mac)
        print(plan,'change',comp,'relative to Mac',mac)
    out=HERE/'results/ordered.json'
    tmp=out.with_suffix('.tmp')
    with tmp.open('x') as f:json.dump(summary,f,indent=1,allow_nan=False)
    tmp.replace(out)
if __name__=='__main__':
    os.umask(0o077)
    main()
