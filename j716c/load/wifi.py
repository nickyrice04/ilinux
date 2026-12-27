#!/usr/bin/env python3
"""wifi.py LABEL: round trip to the router and to a public site, idle and during a download. Stores times and signal only: no names, no addresses. Run through flock."""
import json, re, subprocess as sp, sys, time
URL = 'https://geo.mirror.pkgbuild.com/iso/latest/archlinux-x86_64.iso'
gw = sp.run(['ip', '-4', 'route', 'show', 'default'], capture_output=True, text=True).stdout.split()[2]; out = open(f'runs/{sys.argv[1]}.jsonl', 'a', buffering=1)
def pct(x, p): x = sorted(x); return round(x[min(len(x) - 1, int(p * len(x)))], 2) if x else None
def ping(n, gap):
    o = sp.run(['ping', '-n', '-c', str(n), '-i', str(gap), '-W', '2', gw], capture_output=True, text=True).stdout
    t = [float(v) for v in re.findall(r'time=([\d.]+)', o)]; return dict(n=n, lost=n - len(t), p50=pct(t, .5), p90=pct(t, .9), p99=pct(t, .99), max=max(t, default=None))
def fetch(n):
    r = []
    for _ in range(n):
        a = time.perf_counter(); sp.run(['resolvectl', 'query', '--cache=no', '--legend=no', 'ping.archlinux.org'], stdout=sp.DEVNULL, stderr=sp.DEVNULL); d = (time.perf_counter() - a) * 1e3
        o = sp.run(['curl', '-s', '-m', '8', '-o', '/dev/null', '-w', '%{time_total}', 'http://ping.archlinux.org/nm-check.txt'], capture_output=True, text=True).stdout; r.append((d, float(o or 'nan') * 1e3)); time.sleep(.3)
    return dict(dns_p50=pct([x[0] for x in r], .5), dns_max=pct([x[0] for x in r], 1), http_p50=pct([x[1] for x in r], .5), http_max=pct([x[1] for x in r], 1))
def link():
    o = sp.run(['iw', 'dev', 'wlp1s0f0', 'link'], capture_output=True, text=True).stdout; return {k: float(m[1]) for k, p in (('signal_dbm', r'signal: (-?\d+)'), ('rx_mbit', r'rx bitrate: ([\d.]+)'), ('tx_mbit', r'tx bitrate: ([\d.]+)'), ('freq', r'freq: ([\d.]+)')) if (m := re.search(p, o))}
def rec(**k): out.write(json.dumps(k) + '\n'); print(k, flush=True)
rec(state='idle, one ping a second', **ping(12, 1), **link()); rec(state='idle, ten pings a second', **ping(100, .1)); rec(state='idle', **fetch(6))
p = sp.Popen(['curl', '-s', '-o', '/dev/null', '--max-time', '16', '-w', '%{speed_download}', URL], stdout=sp.PIPE, text=True); time.sleep(3)
rec(state='download, ten pings a second', **ping(80, .1)); rec(state='download', **fetch(3)); o = p.communicate()[0]; rec(state='download speed', MB_per_s=round(float(o) / 1e6, 1), **link())
