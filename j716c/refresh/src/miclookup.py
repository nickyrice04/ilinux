"""Run each installed or packaged speakerguardd-v2 microphone lookup on made-up card lists. Opens no device."""
import json, sys
sys.dont_write_bytecode = True
sys.path.insert(0, '/home/omarchy/Projects/eyelinux/summit/system/micpath/transition')
import compare
W = {'-20 (installed)': '/usr/lib/speakerguardd-v2/wiring.py',
     '-46 (testing-20261223.12)': '/home/omarchy/Projects/eyelinux/summit/rollout/refresh/lab/bin/sys/speakerguardd-v2-1.0.0alpha.2-46-aarch64/usr/lib/speakerguardd-v2/wiring.py'}
print(json.dumps({v: {c: compare.lookup(compare.load(p, 'w' + str(i)), 'J716', cards) for c, cards in compare.CASES.items()}
                  for i, (v, p) in enumerate(W.items())}, indent=1))
