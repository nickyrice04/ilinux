"""Extra duty only for a cool, lightly powered start on AC. No new CPU ceiling.

This module becomes part of the checked requester, after its independent
health, activity, ownership, profile, lid, charger and temperature gates.
Only the normal H + short combination is eligible. The existing higher
single-core checks, lower thermal stages and CPU-manager interlock remain.
"""

class Reserve:
    def __init__(self):
        self.parallel_end=0.
        self.rearm=0.
        self.last=None

    def parallel(self,now,busy,temp,watts,clear):
        # One bounded window per 30 seconds. No banking unused seconds.
        reset=(self.last is None or now-self.last>.35 or now<self.last)
        self.last=now
        if reset:self.parallel_end=0.
        if not clear or busy<4 or temp>=62. or watts>=44.:
            self.parallel_end=0.
            return False
        if now>=self.rearm and temp<55. and watts<37.:
            self.parallel_end=now+5.6
            self.rearm=now+30.
        return now<self.parallel_end

    @staticmethod
    def single(elapsed,busy,top,temp,watts):
        # Once a single extension ceases to qualify the stock light controller
        # ends that burst and enforces its usual four-second recovery.
        return (0<=elapsed<4.9 and .70<=busy<1.55 and top>=.70 and
                temp<58. and watts<23.)

RESERVE_KEY=Path('/run/eyelinux-reserve/selection')
def reserve_active():
    # Trial keys expire after 75 s even on process loss or a wall-clock jump.
    try:
        fd=safe_open(RESERVE_KEY,os.O_RDONLY,UID)
        try:
            key=os.pread(fd,3,0)
            age=time.time()-os.fstat(fd).st_mtime
            return key==b'T' and 0<=age<75 and age<CLOCK()
        finally:os.close(fd)
    except (OSError,RuntimeError,ValueError):
        return False
