"""Everyday tasks started from an idle machine, on a fixed schedule. Reads sensors, changes nothing."""
import json, os, statistics as st, subprocess as sp, sys, threading, time
from pathlib import Path
H=Path(__file__).resolve().parent; W=H/'work'
HW=next(p for p in Path('/sys/class/hwmon').glob('hwmon*') if (p/'name').read_text().strip()=='macsmc_hwmon')
def chan(kind,label):
    p=next(p for p in HW.glob(kind+'*_label') if p.read_text().strip()==label)
    return p.with_name(p.name.replace('_label','_input'))
PWR,HOT=chan('power','Total System Power'),chan('temp','TCMb')
POL=[Path(f'/sys/devices/system/cpu/cpufreq/policy{i}') for i in (0,6,12)]
