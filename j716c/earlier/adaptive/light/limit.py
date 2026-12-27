# A short, root-written authorization accompanies only the one-thread requests.
EY_LIGHT = (3240000,3696000,4044000,4308000,4608000)
EY_RECEIPT = Path('/run/eyelinux-cpu/light-ok')
EY_HIGH = EY_HIGH + EY_LIGHT

def ey_light(request,value,paths,temp):
    if value not in EY_LIGHT:
        return value
    try:
        # Leave independent administrator requests alone. Our existing root-only
        # ownership record covers both the pending write and the completed write.
        if not EY_OWN.exists():
            return value
        owner=json.loads(EY_OWN.read_bytes())
        if owner['from']!=[value,request.stat().st_mtime_ns] and owner['pending']!=value:
            return value
        if temp is None or not 1<temp<66 or not ey_enabled() or not ey_guarded(request,value):
            return EY_BASE
        stamp,sent,started=json.loads(EY_RECEIPT.read_bytes())
        now=time.clock_gettime(time.CLOCK_BOOTTIME)
        if not (value==stamp and started<=sent and 0<=now-sent<.35 and 0<=now-started<7.1):
            return EY_BASE
        if len(paths)!=3 or any(int((p/'scaling_min_freq').read_bytes())!=300000 for p in paths):
            return EY_BASE
        return value
    except (OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError):
        return EY_BASE
