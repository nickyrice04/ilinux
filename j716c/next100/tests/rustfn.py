"""rustfn.py OLD NEW FILE...: which functions of the old source are the same, changed or gone in the new one? Text comparison, comments ignored."""
import re, sys
from pathlib import Path
def functions(text):
    text = re.sub(r"//[^\n]*", "", text); out = {}
    for m in re.finditer(r"\bfn (\w+)", text):
        i = text.find("{", m.end()); j = text.find(";", m.end())
        if i < 0 or 0 <= j < i and "[" not in text[m.end():j]: continue
        depth = 0
        for k in range(i, len(text)):
            depth += (text[k] == "{") - (text[k] == "}")
            if not depth: break
        out.setdefault(m[1], []).append(" ".join(text[m.start():k + 1].split()))
    return out
a, b = Path(sys.argv[1]), Path(sys.argv[2])
for f in sys.argv[3:]:
    x, y = functions((a / f).read_text()), functions((b / f).read_text())
    ch = [n for n in x if n in y and x[n] != y[n]]
    print(f"{f}: {len(x)} functions in 58, the same in 100: {sum(x[n] == y.get(n) for n in x)}; changed: {', '.join(ch) or 'none'}; gone: {', '.join(n for n in x if n not in y) or 'none'}; new: {', '.join(n for n in y if n not in x) or 'none'}")
