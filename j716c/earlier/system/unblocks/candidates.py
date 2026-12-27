"""Two reversible edits to the CPU boost commands, applied to source text in memory.

`python3 -IB candidates.py` writes explain.diff and wait.diff beside this file. It
never writes to a tool, opens a lock file or starts a program.
"""
import difflib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BOOST = ROOT/'adaptive/eyelinux-boost'
CLIENT = ROOT/'auto/client.py'
GUARD = ROOT/'auto/guard.py'
BUILT = ROOT/'auto/eyelinux-auto'
SHARED = ROOT/'reuse/session_lock.py'

OLD = '        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)\n'
TEXT = ("('another Eyelinux boost, test or local model session holds the shared lock. '\n"
        "                               'Nothing was started. Finish or close it, then run this again. '\n"
        "                               'If you paused it with Ctrl+Z, run fg in its terminal first.')")

# Idea 1: one attempt, as now. Only the wording of a refusal changes.
EXPLAIN = ('        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)\n'
           '        except BlockingIOError:\n'
           '            raise RuntimeError'+TEXT+' from None\n')

# Idea 2: the same nonblocking attempt repeated for three seconds, then idea 1's wording.
WAIT = ('        give_up=time.monotonic()+3\n'
        '        while True:\n'
        '            try:\n'
        '                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)\n'
        '                break\n'
        '            except BlockingIOError:\n'
        '                if time.monotonic()>=give_up:\n'
        '                    raise RuntimeError'+TEXT.replace('\n', '\n        ')+' from None\n'
        '                time.sleep(.1)\n')

IDEAS = {'today': OLD, 'explain': EXPLAIN, 'wait': WAIT}


def edit(text, idea):
    if text.count(OLD) != 1:
        raise ValueError('The lock line moved. Review the edit before using it.')
    return text.replace(OLD, IDEAS[idea])


def built(client):
    """The same text auto/build.py writes."""
    return '#!/usr/bin/python3 -IB\nGUARD='+repr(GUARD.read_text())+'\n'+client


def boost(idea='today'):
    return edit(BOOST.read_text(), idea)


def auto(idea='today'):
    return built(edit(CLIENT.read_text(), idea))


def diff(idea):
    parts = []
    for path in (BOOST, CLIENT):
        name = str(path.relative_to(ROOT))
        before = path.read_text()
        parts += difflib.unified_diff(before.splitlines(True), edit(before, idea).splitlines(True),
                                      'a/'+name, 'b/'+name)
    return ''.join(parts)


if __name__ == '__main__':
    for idea in ('explain', 'wait'):
        (HERE/(idea+'.diff')).write_text(diff(idea))
        print(idea+'.diff written')
