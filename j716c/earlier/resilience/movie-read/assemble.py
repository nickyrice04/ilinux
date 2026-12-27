"""Build one reviewed Studio/Shots source diff. No changes to the project or installed app."""
import difflib
from pathlib import Path
import sys
import textwrap

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fixtures as f

c = f.candidate
once = c.once
PINS = {HERE.parent/'large-projects/integrated.patch': '223d44e4c492c3289f1b89fe2d20b6ba33df1220178541bf349ba00682c0980e',
        HERE/'movie-read.patch': '85e064c7ebf28de77f0b59c8dffad04d01f8d5cae6f1baff6534e12c6015a0d5'}


def ledger(text):
    # A complete receipt is still verified before any shot can be reused.
    text = once(text, "data=json.loads(os.pread(src.fd,src.before[2],0))",
                "data=json.loads(read_sidecar(src,64<<20))")
    text = once(text, "        self.index={s['fingerprint']:s for s in read_batch(self.base)['shots']}",
                """        self.index={}
        for shot in read_batch(self.base)['shots']:
            self.index[shot['fingerprint']]={mode:(row['file'],row['bytes'],row['sha256'])
                                             for mode,row in shot['outputs'].items()}""")
    text = once(text, "set(old['outputs'])", "set(old)")
    return once(text, "            src=old['outputs'][variant]",
                """            name,size,digest=old[variant]
            src={'file':name,'bytes':size,'sha256':digest}""")


def timeline(text):
    # Use the same per-clip builder for the public materialized tree and the
    # repeatable iterator used for export, byte comparison and reference checks.
    start, end = text.index("def timeline(batch,variant):"), text.index("    data=dict(OTIO_SCHEMA='Timeline.1'")
    clip = text[text.index("        output=shot['outputs'][variant]", start):text.index("        video.append(clip)")]
    fixed = """def make_clip(shot,variant,fps):
""" + textwrap.indent(textwrap.dedent(clip), '    ') + """    return clip


class Clips:
    def __init__(self,shots,variant,fps,audio):
        self.shots,self.variant,self.fps,self.audio=shots,variant,fps,audio

    def __len__(self):
        return len(self.shots)

    def __iter__(self):
        for shot in self.shots:
            if self.audio and not shot['wav']:
                yield item('Gap.1','Silence',span(0,shot['count'],self.fps))
            else:
                yield make_clip(shot,self.variant,self.fps)


def timeline(batch,variant,*,stream=False):
    fps=Fraction(batch['fps'])
    first=timecode_frame(batch['start_tc'],fps) if batch.get('start_tc') else 0
    def children(audio):
        clips=Clips(batch['shots'],variant,fps,audio)
        return clips if stream else list(clips)
    tracks=[item('Track.1','Picture',kind='Video',children=children(False))]
    if any(shot['wav'] for shot in batch['shots']):
        tracks.append(item('Track.1','Sound',kind='Audio',children=children(True)))
"""
    text = text[:start] + fixed + text[end:]
    text = once(text, "    expected=timeline(batch,variant)", """    need(0<src.before[2]<=LIMIT,'Unexpected project metadata size.')
    expected=timeline(batch,variant,stream=True)""")
    text = once(text, "            for piece in pieces(timeline(batch,variant)):\n                f.write(piece)",
                """            length=0
            for piece in pieces(timeline(batch,variant,stream=True)):
                length+=len(piece)
                need(length<=LIMIT,'Unexpected project metadata size.')
                need(f.write(piece)==len(piece),'Incomplete timeline write.')""")
    return text


def sources():
    for path, pin in PINS.items():
        c.read(path, pin)
    if c.diff() != c.read(HERE.parent/'large-projects/integrated.patch'):
        raise ValueError('base proposal changed')
    old = f.texts(False)
    changed = f.proposal(f.texts(True))
    changed['shots/ledger.py'] = ledger(changed['shots/ledger.py'])
    changed['shots/timeline.py'] = timeline(changed['shots/timeline.py'])
    keys = sorted(k for k in old if changed[k] != old[k])
    if set(keys) != {*c.PINS, 'shots/timeline.py'}:
        raise ValueError('unexpected file list')
    return old, changed, keys


def diff():
    old, changed, keys = sources()
    text = ''.join(''.join(difflib.unified_diff(old[rel].splitlines(True), changed[rel].splitlines(True),
                   'a/'+c.PREFIX+rel, 'b/'+c.PREFIX+rel)) for rel in keys)
    for rel in keys:
        if c.apply(old[rel], rel, text) != changed[rel]:
            raise ValueError('round-trip mismatch')
        compile(changed[rel], rel, 'exec')
    return text


def review():
    text = diff()
    if c.read(HERE/'combined.patch') != text:
        raise ValueError('combined patch changed')
    return c.sha(text.encode())


if __name__ == '__main__':
    if sys.argv[1:] == ['--diff']:
        sys.stdout.write(diff())
    elif not sys.argv[1:]:
        print('Verified all seven source changes', review())
    else:
        sys.exit('assemble.py [--diff]')
