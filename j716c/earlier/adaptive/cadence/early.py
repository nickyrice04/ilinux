# The early step is an optional *lower* stage of the same adaptive policy.
# All gates for a higher light-thread request are unchanged.
CADENCE = Path('/var/lib/eyelinux-cadence/active')

def cadence():
    fd=safe_open(CADENCE,os.O_RDONLY,UID)
    try:
        key=os.pread(fd,2,0)
        if key in (b'a',b'b'):
            age=time.time()-os.fstat(fd).st_mtime
            if not 0<=age<100 or age>CLOCK():return b'0'
            return b'1' if key==b'a' else b'2'
        check(key in (b'0',b'1',b'2'),'invalid cadence option')
        return key
    finally:
        os.close(fd)

def early_step(token,hot,thermal):
    # Only after the usual AC, display, cooldown, telemetry and ownership
    # checks. The ordinary power-profile and direct hotspot checks still run.
    if thermal>=60 or light_control(LIGHT_WAKE)!=b'1':
        return BASE
    if not all(int((p/'scaling_min_freq').read_bytes())==300000 for p in POL):
        return BASE
    raw=int(hot.read_bytes())/1000
    check(1<raw<100,'hotspot invalid')
    if raw>=60 or light_budget(hot)>=24:return BASE
    # Only the first step can be requested after one active sample.
    return 2964 if token[0] in (2304000,2964000) else 2304
