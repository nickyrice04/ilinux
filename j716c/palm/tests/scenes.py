"""Made-up finger reports in this trackpad's format (report 0x75: 38-byte header, 30 bytes a contact, 125 a second).

Sizes come from the public notes on this model (upstream 8aaa9028e, fd4732dc6 and #6060), not from anybody's hands here:
finger with a hand class up to 1144 wide, palms from 1378, a brush 1690 x 690 with touch 173, flat thumb 2368 (class 1).
Not published, so assumed: touch sizes of finger, thumb and resting palm, all forces, and how fast a palm drifts.
Positions in 0.01 mm from the pad's centre (x) and front edge (y, up)."""
import random, struct

FINGER = dict(cls=2, tool=(980, 820), touch=(250, 210), force=30)
THUMB = dict(cls=1, tool=(2368, 1500), touch=(600, 420), force=40)
LIGHT = dict(cls=12, tool=(1690, 690), touch=(173, 120), force=15)     # the brush upstream published: smaller than a fingertip
PALM = dict(cls=7, tool=(2100, 1500), touch=(640, 480), force=45)      # resting palm below libinput's size limit
HEAVY = dict(cls=7, tool=(2560, 1900), touch=(1100, 900), force=90)    # full palm: libinput's size limit catches it


def frame(contacts, button=0):
    h = bytearray(38)
    h[0], h[22], h[23] = 0x75, len(contacts), button
    out = bytes(h)
    for c in contacts:
        t = c['touch'] if c['state'] in (3, 4) or c.get('early') else (0, 0)
        out += struct.pack('<HHhhhhHHHHHHHhH', c['id'] | c['state'] << 8, c['cls'], int(c['x']), int(c['y']), 0, 0,
                           *c['tool'], 16384, *t, 0, 0, c['force'] if c['state'] in (3, 4) else 0, 0)
    return out


class Scene:
    """Contacts are paths: id, kind, when they land and lift (in frames), a function giving the position."""
    def __init__(self): self.paths, self.buttons, self.keys, self.cls_at = [], [], [], {}

    def touch(self, id, kind, start, end, pos, **over):
        self.paths.append((id, {**kind, **over}, start, end, pos)); return self

    def press(self, a, b): self.buttons.append((a, b)); return self

    def lines(self):
        last = max([p[3] for p in self.paths] + [k[0] for k in self.keys] + [0]) + 5
        out = []
        for n in range(last):
            cs = []
            for id, kind, a, b, pos in self.paths:
                # two reports of approach, one of landing, then touching; lifting, lingering, gone
                s = {a - 2: 1, a - 1: 2, a: 3, b: 5, b + 1: 6, b + 2: 7}.get(n, 4 if a < n < b else 0)
                if not s or s in (1, 2) and kind.get('sudden'): continue
                x, y = pos(min(max(n, a), b - 1) - a)
                c = dict(kind, id=id, state=s, x=x, y=y)
                c.update(self.cls_at.get((id, n - a), {}))
                cs.append(c)
            down = any(a <= n < b for a, b in self.buttons)
            keys = [k for k in self.keys if k[0] == n]
            out.append(f'P {8} ' + frame(cs, int(down)).hex())
            for _, code, on in keys:
                out.append(f'K 0 01{"00"}00{code if on else 0:02x}{"00" * 4}')
        return out


def at(x, y): return lambda n: (x, y)
def line(x, y, dx, dy): return lambda n: (x + dx * n, y + dy * n)          # per report, 0.01 mm
def typing(s, first, last, every=18):
    for i, n in enumerate(range(first, last, every)): s.keys += [(n, 4 + i % 20, 1), (n + 6, 4 + i % 20, 0)]
    return s


def normal():
    S = {}
    S['pointing'] = Scene().touch(1, FINGER, 2, 80, line(-2000, 5000, 40, 10))
    S['slow pointing'] = Scene().touch(1, FINGER, 2, 120, line(0, 5000, 4, -3))
    S['two-finger scroll'] = Scene().touch(1, FINGER, 2, 80, line(-900, 3000, 1, 35)).touch(2, FINGER, 3, 80, line(900, 3200, 1, 35))
    S['tap'] = Scene().touch(1, FINGER, 2, 12, at(0, 5000))
    S['two-finger tap'] = Scene().touch(1, FINGER, 2, 12, at(-900, 5000)).touch(2, FINGER, 2, 12, at(900, 5000))
    S['click'] = Scene().touch(1, FINGER, 2, 50, at(0, 5000), force=160).press(15, 28)
    S['click-drag'] = Scene().touch(1, FINGER, 2, 100, lambda n: (-2000 + max(0, n - 20) * 40, 5000), force=160).press(12, 90)
    S['two-finger click'] = Scene().touch(1, FINGER, 2, 60, at(-900, 5000), force=90).touch(2, FINGER, 3, 60, at(900, 5100), force=90).press(20, 34)
    S['thumb resting, finger pointing'] = Scene().touch(1, THUMB, 2, 100, at(-1500, 600)).touch(2, FINGER, 20, 100, line(0, 5500, 35, 12))
    S['thumb click, finger drags'] = Scene().touch(1, THUMB, 2, 100, at(-500, 700), force=170).touch(2, FINGER, 10, 100, lambda n: (max(0, n - 15) * 30, 5200)).press(18, 92)
    S['wide flat thumb pointing'] = Scene().touch(1, THUMB, 2, 80, line(-1500, 3000, 40, 5))
    S['three-finger swipe'] = Scene().touch(1, FINGER, 2, 70, line(-1800, 5000, 45, 0)).touch(2, FINGER, 2, 70, line(0, 5400, 45, 0)).touch(3, FINGER, 3, 70, line(1800, 5000, 45, 0))
    S['pinch'] = Scene().touch(1, FINGER, 2, 70, line(-600, 4500, -25, -25)).touch(2, FINGER, 2, 70, line(600, 5700, 25, 25))
    # what upstream saw fingers do on this pad: the hand class appears on a finger up to 1144 wide
    S['finger with a hand class, 1144 wide'] = Scene().touch(1, FINGER, 2, 80, line(-2000, 5000, 40, 10), cls=6, tool=(1144, 900))
    s = Scene().touch(1, FINGER, 2, 80, line(-2000, 5000, 40, 10)); s.cls_at = {(1, 0): dict(cls=12, tool=(1500, 700)), (1, 30): dict(cls=7, tool=(1500, 700))}
    S['one wrong report at landing and one mid-stroke'] = s
    S['finger felt before it lands'] = Scene().touch(1, FINGER, 2, 80, line(-2000, 5000, 40, 10), early=1)
    S['one finger lifts as another lands'] = Scene().touch(1, FINGER, 2, 40, line(-2000, 5000, 30, 0)).touch(2, FINGER, 40, 80, line(-700, 5100, 30, 0))
    S['drag past the pad edge, finger swapped'] = Scene().touch(1, FINGER, 2, 60, lambda n: (3000 + n * 40, 4000), force=160).touch(2, FINGER, 50, 110, lambda n: (-2000 + n * 40, 4300), force=160).press(8, 104)
    return S


def palms():
    S = {}
    drift = line(4000, 1200, 6, 3)
    S['light palm alone, drifting 8 mm'] = Scene().touch(1, LIGHT, 2, 122, drift)
    S['light palm, touch 322, drifting 8 mm'] = Scene().touch(1, LIGHT, 2, 122, drift, touch=(322, 200))
    S['resting palm alone, drifting 8 mm'] = Scene().touch(1, PALM, 2, 122, drift)
    S['full palm alone, drifting 8 mm'] = Scene().touch(1, HEAVY, 2, 122, drift)
    S['light hand of class 13'] = Scene().touch(1, LIGHT, 2, 122, drift, cls=13)
    S['light palm without any approach report'] = Scene().touch(1, LIGHT, 2, 122, drift, sudden=1)
    S['palm beside a pointing finger'] = Scene().touch(1, LIGHT, 2, 140, line(4500, 1200, 1, 0)).touch(2, FINGER, 20, 140, line(-1500, 5000, 30, 12))
    S['palm lands while a finger points'] = Scene().touch(2, FINGER, 2, 160, line(-2500, 5000, 25, 10)).touch(1, LIGHT, 60, 160, line(4500, 1200, 1, 0))
    S['palm beside a click, 30 mm apart'] = Scene().touch(1, LIGHT, 2, 90, at(2800, 2200)).touch(2, FINGER, 20, 90, at(0, 3300), force=160).press(40, 54)
    S['palm beside a click-drag'] = Scene().touch(1, LIGHT, 2, 140, at(4500, 1500)).touch(2, FINGER, 20, 140, lambda n: (-2000 + max(0, n - 25) * 30, 4500), force=160).press(38, 132)
    S['palm beside a two-finger scroll'] = Scene().touch(3, LIGHT, 2, 110, at(4500, 1200)).touch(1, FINGER, 20, 110, line(-900, 3000, 1, 35)).touch(2, FINGER, 21, 110, line(900, 3200, 1, 35))
    S['typing, palm stays and drifts after'] = typing(Scene().touch(1, LIGHT, 30, 330, line(4000, 1200, 4, 2)), 4, 150)
    S['typing, two palms stay, then a finger points'] = typing(Scene().touch(1, LIGHT, 30, 330, at(4500, 1200)).touch(2, PALM, 34, 330, at(-4500, 1200)).touch(3, FINGER, 250, 330, line(0, 5000, 30, 10)), 4, 150)
    S['palm down, then typing, drifts after'] = typing(Scene().touch(1, LIGHT, 2, 330, line(4000, 1200, 3, 2)), 30, 150)
    S['palm lands just after the last key'] = typing(Scene().touch(1, LIGHT, 112, 330, line(4000, 1200, 4, 2)), 4, 100)
    S['heel of the pointing hand moves along'] = Scene().touch(1, LIGHT, 2, 140, line(2500, 900, 18, 6)).touch(2, FINGER, 6, 140, line(-500, 5500, 30, 10))
    S['heel of the scrolling hand moves along'] = Scene().touch(3, LIGHT, 2, 110, line(3000, 500, 1, 18)).touch(1, FINGER, 6, 110, line(-900, 3000, 1, 35)).touch(2, FINGER, 7, 110, line(900, 3200, 1, 35))
    S['palm resting, three-finger swipe'] = Scene().touch(4, LIGHT, 2, 90, at(-5500, 900)).touch(1, FINGER, 20, 90, line(-1800, 5000, 45, 0)).touch(2, FINGER, 20, 90, line(0, 5400, 45, 0)).touch(3, FINGER, 21, 90, line(1800, 5000, 45, 0))
    S['LIMIT: a finger read as a hand, 1300 wide, two reports'] = lim = Scene().touch(1, FINGER, 2, 80, line(-2000, 5000, 40, 10))
    lim.cls_at = {(1, 20): dict(cls=7, tool=(1300, 900)), (1, 21): dict(cls=7, tool=(1300, 900))}
    S['palm brush of one report'] = Scene().touch(1, LIGHT, 2, 3, at(4000, 1000))
    S['finger reuses the palm\'s number at once'] = Scene().touch(1, LIGHT, 2, 60, at(4000, 1200)).touch(1, FINGER, 65, 140, line(-2000, 5000, 40, 10))
    return S


def fuzz(rng):
    """Anything a hand without a palm can do: 1 to 5 contacts, no hand class wider than a finger for two reports in a row."""
    s = Scene()
    for i in range(rng.randint(1, 5)):
        a = rng.randint(2, 60); b = a + rng.randint(1, 60)
        kind = dict(rng.choice([FINGER, FINGER, THUMB]))
        cls = rng.choice([0, 1, 2, 2, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13])
        w = rng.randint(300, 1200 if cls in (6, 7, 8, 12, 13) else 3000)
        kind.update(cls=cls, tool=(w, rng.randint(200, w)), touch=(rng.randint(80, 1200), rng.randint(60, 900)), force=rng.randint(0, 400))
        if rng.random() < .3: kind['early'] = 1
        s.touch(i + 1, kind, a, b, line(rng.randint(-7000, 7000), rng.randint(0, 9000), rng.randint(-60, 60), rng.randint(-60, 60)))
        if rng.random() < .3: s.cls_at[(i + 1, rng.randint(0, 40))] = dict(cls=rng.choice([6, 7, 8, 12, 13]), tool=(rng.randint(1201, 3000), 900))
    if rng.random() < .5: a = rng.randint(0, 80); s.press(a, a + rng.randint(1, 60))
    return s


def text(nfuzz, seed):
    rng = random.Random(seed)
    out = []
    for i in range(nfuzz): out += [f'Q fuzz {seed}/{i}'] + fuzz(rng).lines()
    for kind, group in (('normal', normal()), ('palm', palms()), ('after palms', normal())):
        for name, s in group.items(): out += [f'S {kind}: {name}'] + s.lines()
    return '\n'.join(out) + '\n'


def garbage(n, seed):
    """Damaged and random reports: wrong lengths, wrong counts, random contents."""
    rng = random.Random(seed); out = ['Q garbage']
    for _ in range(n):
        k = rng.randint(0, 18); d = bytearray(rng.randbytes(38 + 30 * k)); d[0] = 0x75; d[22] = rng.choice([k, k, k, rng.randint(0, 255)])
        if rng.random() < .2: d = d[:rng.randint(1, len(d))]
        if rng.random() < .1: d[0] = rng.randint(0, 255)
        out.append('P 1 ' + d.hex())
    return '\n'.join(out + ['S after garbage'] + normal()['pointing'].lines()) + '\n'
