"""Compare today's text with both ideas. Pretend time only. Prints and saves results.json."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import candidates
from fakes import NEVER, World, run

HOLDS = [('free, or an old lock file nobody holds', 0), ('another command finishing in 0.4 s', .4),
         ('another command finishing in 2 s', 2), ('another command finishing in 6 s', 6),
         ('a full boost, 300 s', 300), ('an auto session, 600 s', 600),
         ('paused with Ctrl+Z, or left open', NEVER)]
COMMANDS = [('eyelinux-boost -- make', candidates.boost, ['--', 'make']),
            ('eyelinux-auto --session 600', candidates.auto, ['--session', '600'])]


def table():
    rows = []
    for name, source, args in COMMANDS:
        for idea in candidates.IDEAS:
            for label, holds in HOLDS:
                world = World(holds)
                status, text = run(source(idea), args, world)
                rows.append(dict(command=name, idea=idea, holder=label, started=bool(world.started), exit=status,
                                 waited_s=round(world.now-world.start, 2), attempts=len(world.tries), text=text))
    return rows


if __name__ == '__main__':
    rows = table()
    (HERE/'results.json').write_text(json.dumps(dict(kind='simulated clock and lock, real command text', rows=rows), indent=1)+'\n')
    for r in rows:
        print(f"{r['command'][:14]} {r['idea']:8} {r['holder'][:40]:40} started={r['started']!s:5} exit={r['exit']} "
              f"wait={r['waited_s']:<5} tries={r['attempts']}")
    for idea in candidates.IDEAS:
        for name in ('eyelinux-boost -- make', 'eyelinux-auto --session 600'):
            print(f'\n[{idea}] {name}\n  '+next(r['text'] for r in rows if r['idea'] == idea and r['command'] == name and r['exit']))
