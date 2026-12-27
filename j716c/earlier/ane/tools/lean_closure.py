"""Report the Lean import closure of a root module in a source tree (read-only text scan).
Usage: python3 -I lean_closure.py REPO_ROOT ROOT_MODULE [ROOT_MODULE...]"""
import re, sys
from pathlib import Path
root = Path(sys.argv[1]).resolve()
imp = re.compile(r'^\s*(?:public\s+|meta\s+|private\s+)*import\s+(?:all\s+)?([A-Za-z0-9_.]+)', re.M)
seen, stack, lines = set(), list(sys.argv[2:]), 0
while stack:
    m = stack.pop()
    if m in seen: continue
    p = root / (m.replace('.', '/') + '.lean')
    if not p.is_file(): continue          # Init/Std/Lean modules from the toolchain
    seen.add(m)
    text = p.read_text(encoding='utf-8')
    lines += text.count('\n')
    stack.extend(imp.findall(text))
proofs = sorted(x for x in seen if x.startswith('Vane.Proofs'))
print(f"modules={len(seen)} lines={lines} proof_modules={len(proofs)}")
