# SPDX-License-Identifier: MIT
"""Shorten a cool wait on a verified automatic CPU request. Never set a hardware value."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import select
import stat
import sys
import time

EY_VENDOR = Path('/usr/local/lib/ilinux/thermald')
EY_HASH = 'e838d27ca5bfce5dbda20e6e0cd12d9fdfd300f5848f05045a1aa5f107805413'
EY_CONTROL = Path('/var/lib/eyelinux-response/active')
EY_OWN = Path('/run/eyelinux-cpu/owned')
EY_POWER = Path('/sys/class/power_supply/macsmc-ac/online')
EY_PANEL = Path('/sys/class/backlight/apple-panel-bl/actual_brightness')
EY_HIGH = (2304000,2652000,2964000)
EY_BASE = 2100000
EY_INTERVAL = .10

def ey_original():
    """On another build, use the installed manager exactly as shipped."""
    if (os.uname().release!='7.3.0-1-58-ARCH' or
        hashlib.sha256(EY_VENDOR.read_bytes()).hexdigest()!=EY_HASH):
        os.execv(str(EY_VENDOR),[str(EY_VENDOR),*sys.argv[1:]])

def ey_enabled():
    fd = os.open(EY_CONTROL,os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW)
    try:
        m = os.fstat(fd)
        return (m.st_uid==1000 and stat.S_ISREG(m.st_mode) and m.st_nlink==1 and
                not m.st_mode&0o022 and os.read(fd,2)==b'1')
    finally:
        os.close(fd)

def ey_guarded(request, value):
    if value not in EY_HIGH:
        return False
    owner = json.loads(EY_OWN.read_bytes())
    return (owner['from']==[value, request.stat().st_mtime_ns] or owner['pending']==value) and (
            EY_POWER.read_bytes().strip()==b'1' and int(EY_PANEL.read_bytes())>0)

class EarlyWake:
    def __init__(self):
        self.fd = None

    def close(self):
        fd,self.fd = self.fd,None
        if fd is not None:
            os.close(fd)

    def watch(self, request):
        if self.fd is not None:
            return
        libc = ctypes.CDLL(None)
        fd = libc.inotify_init1(os.O_NONBLOCK|os.O_CLOEXEC)
        if fd<0:
            raise OSError('no notification descriptor')
        # IN_MODIFY only. One ordinary one-second cycle remains the backstop.
        if libc.inotify_add_watch(fd,os.fsencode(request),2)<0:
            os.close(fd)
            raise OSError('no notification watch')
        self.fd = fd

    def before_next(self,request,requested,cap,temp,eligible):
        start = time.monotonic()
        wait = 1.
        try:
            if eligible and temp is not None and 1<temp<72 and ey_enabled():
                self.watch(request)
                # Check after subscribing so a request made during setup is never lost.
                # Drain an older notification without sleeping through the next change.
                while time.monotonic()<start+1:
                    current = int(request.read_bytes())
                    if current!=requested:
                        if ey_guarded(request,current) or (requested in EY_HIGH and current==EY_BASE):
                            wait = EY_INTERVAL
                        break
                    if cap<requested and ey_guarded(request,requested):
                        wait = EY_INTERVAL
                        break
                    if not select.select([self.fd],[],[],max(0,start+1.-time.monotonic()))[0]:
                        break
                    os.read(self.fd,4096)
        except (OSError,ValueError,TypeError,KeyError,OverflowError,AttributeError):
            # A missed hint can add latency. It cannot suppress a normal control iteration.
            self.close()
        time.sleep(max(0,start+wait-time.monotonic()))

ey_wake = EarlyWake()
