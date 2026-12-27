"""Check current profile eligibility and band history. Never print network identifiers."""
from pathlib import Path
import json,os,subprocess as sp,sys,time,re
DEV='wlp1s0f0'
def nm(*args):
    cmd=['/usr/bin/nmcli','-g',*args]
    p=sp.run(cmd,capture_output=True,text=True,timeout=16,env={'PATH':'/usr/bin:/bin','LANG':'C'})
    if p.returncode:raise RuntimeError('NetworkManager query unavailable')
    return p.stdout.strip()
def home():
    uid=nm('GENERAL.CON-UUID','device','show',DEV)
    if not re.fullmatch('[a-f0-9-]{36}',uid):raise ValueError('not connected')
    def cfg(key):return nm(key,'connection','show','uuid',uid)
    if cfg('802-11-wireless.band') or cfg('802-11-wireless.bssid') or cfg('connection.autoconnect')!='yes':
        raise RuntimeError('respect existing band and connection settings')
    if cfg('802-11-wireless-security.key-mgmt')!='wpa-psk':raise RuntimeError('different connection type')
    known=set(re.findall(r'(?:[0-9A-F]{2}:){5}[0-9A-F]{2}',cfg('802-11-wireless.seen-bssids').replace('\\','').upper()))
    return uid,known
def choices(scan):
    uid,known=home()
    key='IN-USE,BSSID,SSID,FREQ,SIGNAL,SECURITY'
    command=('device','wifi','list','ifname',DEV,'--rescan',scan)
    data=nm(key,*command)
    local=[]
    for x in data.splitlines():
        m=re.fullmatch(r'(\*?):((?:[0-9a-fA-F]{2}\\:){5}[0-9a-fA-F]{2}):(.+):(\d+) MHz:(\d+):(.*)',x)
        if not m:continue
        main,bssid,ssid,freq,signal,auth=m.groups()
        bssid=bssid.replace('\\','').upper()
        local.append(dict(current=bool(main),bssid=bssid,ssid=ssid,freq=int(freq),signal=int(signal),auth=auth,known=bssid in known))
    active,=[r for r in local if r['current']]
    others=[r for r in local if r['ssid']==active['ssid'] and not r['current']]
    return uid,active,others
def facts(d):
    return {k:d[k] for k in ['current','freq','signal','auth','known']}
if __name__=='__main__':
    uid,active,others=choices(sys.argv[1])
    print('Same profile, identifiers omitted')
    for r in (active,*others):print(facts(r))
