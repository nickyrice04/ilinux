# Included in the pinned requester, after the original safeguards.
LIGHT_SWITCH = Path('/var/lib/eyelinux-light/level')
LIGHT_WAKE = Path('/var/lib/eyelinux-response/active')
LIGHT_RECEIPT = RUNTIME/'light-ok'
LIGHT_LEVELS = {b'1':3240,b'2':3696,b'3':4044,b'4':4308,b'5':4608}

def light_control(path):
    fd=safe_open(path,os.O_RDONLY,UID)
    try:
        word=os.pread(fd,2,0)
        if path==LIGHT_SWITCH and len(word)==1 and word in b'abcde':
            # A benchmark writes a short lease. A killed lab cannot select a
            # new permanent level, including after a reboot or a long pause.
            stamp=os.fstat(fd).st_mtime
            if not 0<=time.time()-stamp<110 or time.time()-stamp> CLOCK():
                return b'0'
            return bytes([word[0]-48])
        return word
    finally:
        os.close(fd)

def light_budget(hot):
    label=hot.parent/'power1_label'
    check(label.read_text().strip()=='Total System Power','power label')
    watts=int((hot.parent/'power1_input').read_bytes())/1e6
    check(0<watts<190,'system power')
    return watts

class Light:
    """A second gate after the normal request. Never raise an all-core policy."""
    def __init__(self):
        self.start=None
        self.until=0
    def release(self,now,rest):
        if self.start is not None:
            self.until=max(self.until,now+rest)
        self.start=None
    def limit(self,now,policy,target,code,busy,top,temperature,hot):
        if code!=b'H' or target!=2964 or policy.hold or not policy.busy or now<self.until:
            self.release(now,1.)
            return target
        try:
            level=LIGHT_LEVELS.get(light_control(LIGHT_SWITCH))
            if not level or light_control(LIGHT_WAKE)!=b'1':
                self.release(now,1.)
                return target
            running=self.start is not None
            # Ignore an occasional single-thread migration, never a second busy CPU.
            eligible=(.70<=busy<1.85 and top>=(.48 if running else .78) and
                      (running or policy.confirm>=2) and
                      all(int((p/'scaling_min_freq').read_bytes())==300000 for p in POL))
            if not eligible:
                self.release(now,.6)
                return target
            if temperature>=(66 if running else 60) or light_budget(hot)>=(31 if running else 24):
                self.release(now,4.)
                return target
            if self.start is None:self.start=now
            if not 0<=now-self.start<7.:
                self.release(now,4.)
                return target
            atomic(LIGHT_RECEIPT,json.dumps([level*1000,now,self.start]))
            return level
        except (OSError,ValueError,TypeError,RuntimeError,OverflowError):
            self.release(now,4.)
            return target
