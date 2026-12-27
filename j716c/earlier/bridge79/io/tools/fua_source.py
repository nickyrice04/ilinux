#!/usr/bin/python3
"""NVMe FUA regression check on driver source (offline, read-only, CPU only).

    python3 -IB summit/bridge79/io/tools/fua_source.py [--build 58|79] SRC_DIR

SRC_DIR holds nvme.h, core.c and apple.c, either flat or as a kernel tree's drivers/nvme/host. Every
*.c and *.h file directly in it is scanned (apple-m5-sleep.h and so on).

Apple's ANS acknowledges a FUA write while the data is still only in its volatile cache (comment above
nvme_init_ctrl() in apple.c), so the queue must never advertise FUA. The block layer then follows each
FUA write with a flush. probe.py checks the runtime side (storage.nvme_queue: queue/fua == 0). This tool
checks the source side:

  fua.quirk_bit       nvme.h defines NVME_QUIRK_BROKEN_FUA once, on a bit no other quirk uses
  fua.apple_init      every nvme_init_ctrl() call in apple.c ORs NVME_QUIRK_BROKEN_FUA into the quirks
                      unconditionally (a top-level `|` term, no `?:`, outside any #if)
  fua.quirk_kept      nothing can drop it: nvme_init_ctrl() in core.c stores ctrl->quirks = quirks and does
                      not rewrite quirks first; no ~NVME_QUIRK_BROKEN_FUA anywhere; ctrl quirks are only
                      changed with |= or &= ~<other quirks>
  fua.core_gate       every core.c function that sets BLK_FEAT_FUA clears it, after its last set and at
                      function level, under `if (<ctrl>->quirks & NVME_QUIRK_BROKEN_FUA)`
  fua.apple_features  apple*.c and apple*.h never set BLK_FEAT_FUA, so the 79 ctrl->ns_features cannot carry it

Comments, string literals and `#if 0` regions are blanked before matching; macros whose body names
BLK_FEAT_FUA count as BLK_FEAT_FUA. Exit 0 pass, 1 regression, 2 unavailable (a required file is
missing, unreadable or too large). No input path is printed: each file is identified by its git blob id.
"""
import argparse
import hashlib
import json
import os
import re
import sys

sys.dont_write_bytecode = True
SCHEMA = "eyelinux.bridge79.io.fua_source/1"
CHECK_IDS = ("fua.quirk_bit", "fua.apple_init", "fua.quirk_kept", "fua.core_gate", "fua.apple_features")
REQUIRED = ("nvme.h", "core.c", "apple.c")
SUBDIR = os.path.join("drivers", "nvme", "host")
QUIRK = "NVME_QUIRK_BROKEN_FUA"
FEAT = "BLK_FEAT_FUA"
MAX_FILE = 4 << 20
LITERALS = re.compile(r"//[^\n]*|/\*.*?(?:\*/|\Z)|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'", re.S)
DIRECTIVE = re.compile(r"^[ \t]*#[ \t]*(if|ifdef|ifndef|elif|else|endif)\b(.*)$")
ASSIGN = re.compile(r"\|=|&=|\^=|(?<![=!<>&|^+\-*/%])=(?!=)")
QUIRK_WRITE = re.compile(r"\b([A-Za-z_]\w*(?:(?:->|\.)\w+)*(?:->|\.)quirks)\s*(\|=|&=|\^=|=(?!=))")
BARE_QUIRKS_WRITE = re.compile(r"(?<![\w.>])quirks\s*(\|=|&=|\^=|=(?!=))")
GATE = re.compile(r"if\s*\(\s*[A-Za-z_][\w.>\-]*->quirks\s*&\s*" + QUIRK + r"\s*\)\s*\{?\s*"
                  r"([A-Za-z_]\w*(?:(?:->|\.)\w+)*?)(?:->|\.)features\s*&=\s*~(.*)", re.S)
QUIRK_DEF = re.compile(r"\b(NVME_QUIRK_\w+)\s*=\s*\(?\s*(?:1U?L*\s*<<\s*(\d+)|BIT(?:_ULL)?\s*\(\s*(\d+)\s*\))")


def blank(text):
    """Blank comments, literals and #if 0 regions; offsets, newlines and directive lines are kept."""
    text = LITERALS.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)
    out, stack = [], []
    for line in text.split("\n"):
        m = DIRECTIVE.match(line)
        if m:
            kw, rest = m.group(1), m.group(2).strip()
            if kw.startswith("if"):
                stack.append(kw == "if" and rest == "0")
            elif kw in ("else", "elif") and stack and stack[-1]:
                stack[-1] = False  # #if 0 ... #else: the other branch may be live
            elif kw == "endif" and stack:
                stack.pop()
            out.append(line)
        else:
            out.append(" " * len(line) if any(stack) else line)
    return "\n".join(out)


def pp_depth(text, pos):
    depth = 0
    for line in text[:pos].split("\n"):
        m = DIRECTIVE.match(line)
        if m and m.group(1).startswith("if"):
            depth += 1
        elif m and m.group(1) == "endif":
            depth = max(0, depth - 1)
    return depth


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def group_end(text, i):
    """Index just past the parenthesis group opening at text[i]."""
    depth = 0
    for j in range(i, len(text)):
        if text[j] == "(":
            depth += 1
        elif text[j] == ")":
            depth -= 1
            if depth == 0:
                return j + 1
    return None


def split_top(s, sep):
    parts, depth, cur = [], 0, []
    for c in s:
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == sep and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
    parts.append("".join(cur).strip())
    return parts


def plain_or(expr):
    """True when @expr is terms joined by single `|` at the top level: outside parentheses only names,
    member access (. ->) and `|` appear, so no ?:, &&, ||, &, ~ or comma can make a term conditional."""
    top, depth = [], 0
    for c in expr:
        if c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        elif depth == 0:
            top.append(c)
    top = "".join(top).replace("->", ".")
    return not re.search(r"[^\w\s|.]|\|\s*\|", top) and all(split_top(expr, "|"))


FUNC_NAME = re.compile(r"\b([A-Za-z_]\w*)\s*\((?:[^;{}()]|\([^()]*\))*\)\s*$")


def blocks(text):
    """(open, close, function name or None) for each top-level brace block."""
    out, depth, start = [], 0, None
    for i, c in enumerate(text):
        if c == "{":
            if depth == 0:
                start = i
            depth += 1
        elif c == "}" and depth:
            depth -= 1
            if depth == 0:
                m = FUNC_NAME.search(text[max(0, start - 800):start])
                out.append((start, i, m.group(1) if m else None))
    return out


def statements(text, lo, hi):
    """(offset, brace depth, text) of each statement in text[lo..hi]; depth 1 is the function body."""
    depth, start, start_depth = 0, None, 0
    for i in range(lo, hi + 1):
        c = text[i]
        if start is None and not c.isspace() and c not in ";{}":
            start, start_depth = i, depth
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        if c in ";}" and start is not None:
            yield start, start_depth, text[start:i]
            start = None


def feature_names(texts):
    """BLK_FEAT_FUA plus every macro whose body names it, transitively."""
    defs = {}
    for t in texts:
        for m in re.finditer(r"^[ \t]*#[ \t]*define[ \t]+(\w+)(?:\([^)]*\))?([^\n]*(?:\\\n[^\n]*)*)", t, re.M):
            defs[m.group(1)] = m.group(2)
    names = {FEAT}
    while True:
        more = {n for n, body in defs.items() if n not in names and any(re.search(rf"\b{x}\b", body) for x in names)}
        if not more:
            return names
        names |= more


def mentions(s, names):
    return any(re.search(rf"\b{n}\b", s) for n in names)


def base(lvalue):
    lvalue = re.sub(r"\s+", "", lvalue).lstrip(".")
    return re.sub(r"(?:->|\.)features$", "", lvalue)


def fua_sets(stmt, names):
    """(lvalue base, operator offset) of the first assignment in @stmt that puts a FUA name on its
    right, or None when there is none or it is a clear (&= ~...)."""
    for m in ASSIGN.finditer(stmt):
        rhs = stmt[m.end():]
        if not mentions(rhs, names):
            continue
        if m.group(0) == "&=" and rhs.lstrip().startswith("~"):
            return None
        lhs = re.search(r"([A-Za-z_.][\w.>\-\[\]]*)\s*$", stmt[:m.start()])
        return (base(lhs.group(1)) if lhs else "?"), m.start()
    return None


def git_blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


class Check:
    def __init__(self, src, build=None):
        self.build = build
        self.checks, self.unavailable, self.files = [], [], {}
        self.text = {}
        root = os.path.join(src, SUBDIR) if os.path.isdir(os.path.join(src, SUBDIR)) else src
        try:
            names = sorted(n for n in os.listdir(root) if n.endswith((".c", ".h")))
        except OSError as e:
            self.unavailable.append(f"source directory unreadable ({type(e).__name__})")
            return
        for n in REQUIRED:
            if n not in names:
                self.unavailable.append(f"{n} missing")
        for n in names:
            path = os.path.join(root, n)
            try:
                if not os.path.isfile(path) or os.path.getsize(path) > MAX_FILE:
                    raise ValueError("not a regular file or too large")
                with open(path, "rb") as f:
                    data = f.read(MAX_FILE + 1)
            except (OSError, ValueError) as e:
                if n in REQUIRED:
                    self.unavailable.append(f"{n} unreadable ({type(e).__name__})")
                continue
            self.files[n] = {"git_blob": git_blob(data), "bytes": len(data)}
            self.text[n] = blank(data.decode("utf-8", "replace"))

    def check(self, cid, ok, value, expect):
        self.checks.append({"id": cid, "status": "pass" if ok else "fail", "value": value, "expect": expect})

    def apple_files(self):
        return [n for n in self.text if n.startswith("apple")]

    def run(self):
        if self.unavailable:
            return self
        self.names = feature_names(self.text.values())
        self.quirk_bit()
        self.apple_init()
        self.quirk_kept()
        self.core_gate()
        self.apple_features()
        return self

    def quirk_bit(self):
        defs = [(m.group(1), int(m.group(2) or m.group(3))) for m in QUIRK_DEF.finditer(self.text["nvme.h"])]
        mine = [b for n, b in defs if n == QUIRK]
        shared = sorted(n for n, b in defs if mine and b == mine[0] and n != QUIRK)
        ok = len(mine) == 1 and not shared and mine[0] < 64
        value = {"bit": mine[0] if len(mine) == 1 else mine, "quirks_defined": len(defs)}
        if shared:
            value["shared_with"] = shared
        self.check("fua.quirk_bit", ok, value, f"{QUIRK} defined once on its own bit")

    def apple_init(self):
        calls, problems = [], []
        for n in self.apple_files():
            t = self.text[n]
            for m in re.finditer(r"\bnvme_init_ctrl\s*\(", t):
                end = group_end(t, m.end() - 1)
                args = split_top(t[m.end():end - 1], ",") if end else []
                where = f"{n}:{line_of(t, m.start())}"
                calls.append(where)
                if len(args) != 4:
                    problems.append(f"{where}: {len(args)} arguments")
                    continue
                terms = split_top(args[3], "|")
                if not plain_or(args[3]):
                    problems.append(f"{where}: quirks argument is not a plain OR")
                elif QUIRK not in terms:
                    problems.append(f"{where}: {QUIRK} is not an OR term")
                if pp_depth(t, m.start()):
                    problems.append(f"{where}: inside a preprocessor conditional")
        if not calls:
            problems.append("no nvme_init_ctrl() call in apple*.c/h")
        self.check("fua.apple_init", not problems, {"calls": calls, "problems": problems} if problems else
                   {"calls": calls}, f"every apple nvme_init_ctrl() call passes {QUIRK} unconditionally")

    def quirk_kept(self):
        problems = []
        for n, t in self.text.items():
            for m in re.finditer(r"~", t):
                rest = t[m.end():].lstrip()
                operand = rest[:group_end(rest, 0) or 0] if rest.startswith("(") else \
                    (re.match(r"\w*", rest).group(0))
                if re.search(rf"\b{QUIRK}\b", operand):
                    problems.append(f"{n}:{line_of(t, m.start())}: ~{QUIRK}")
            for m in QUIRK_WRITE.finditer(t):
                op = m.group(2)
                rhs = t[m.end():t.find(";", m.end())]
                where = f"{n}:{line_of(t, m.start())}"
                if op == "|=" or (op == "&=" and rhs.lstrip().startswith("~")):
                    continue
                if op == "=" and n == "core.c" and m.group(1).endswith("ctrl->quirks") and rhs.strip() == "quirks" \
                        and self.function_at("core.c", m.start()) == "nvme_init_ctrl":
                    continue
                problems.append(f"{where}: {m.group(1)} {op}")
        init = [b for b in blocks(self.text["core.c"]) if b[2] == "nvme_init_ctrl"]
        if len(init) != 1:
            problems.append(f"core.c: {len(init)} nvme_init_ctrl() definitions")
        else:
            body = self.text["core.c"][init[0][0]:init[0][1]]
            if not re.search(r"\bctrl->quirks\s*=\s*quirks\s*;", body):
                problems.append("core.c: nvme_init_ctrl() does not store ctrl->quirks = quirks")
            if BARE_QUIRKS_WRITE.search(body):
                problems.append("core.c: nvme_init_ctrl() rewrites its quirks argument")
        self.check("fua.quirk_kept", not problems, problems or None,
                   f"ctrl->quirks keeps {QUIRK} from nvme_init_ctrl() on")

    def function_at(self, name, pos):
        for lo, hi, fn in blocks(self.text[name]):
            if lo <= pos <= hi:
                return fn
        return None

    def core_gate(self):
        t, functions, problems = self.text["core.c"], {}, []
        for lo, hi, fn in blocks(t):
            sets, gates = [], []
            for off, depth, stmt in statements(t, lo, hi):
                found = fua_sets(stmt, self.names)
                if found:
                    sets.append((off + found[1], found[0]))
                g = GATE.match(stmt)
                if g and mentions(g.group(2), self.names) and depth == 1 and not pp_depth(t, off):
                    gates.append((off, base(g.group(1))))
            if not sets:
                continue
            name = fn or f"block@{line_of(t, lo)}"
            functions[name] = {"sets": [line_of(t, o) for o, _ in sets], "gate": None}
            for target in sorted({s for _, s in sets}):
                last = max(o for o, s in sets if s == target)
                after = [o for o, g in gates if g == target and o > last]
                if after:
                    functions[name]["gate"] = line_of(t, after[-1])
                else:
                    problems.append(f"{name}: {target} gets {FEAT} at core.c:{line_of(t, last)} with no quirk "
                                    "clear after it")
        if not functions:
            problems.append(f"core.c never sets {FEAT}: source layout changed, review by hand")
        self.check("fua.core_gate", not problems, {"functions": functions, "problems": problems} if problems
                   else {"functions": functions}, f"each {FEAT} set in core.c is followed by the {QUIRK} clear")

    def apple_features(self):
        hits = []
        for n in self.apple_files():
            t = self.text[n]
            for off, _, stmt in statements(t, 0, len(t) - 1) if t else ():
                found = fua_sets(stmt, self.names)
                if found:
                    hits.append(f"{n}:{line_of(t, off + found[1])}")
        self.check("fua.apple_features", not hits, hits or None, f"apple*.c/h never set {FEAT}")

    def doc(self):
        if self.unavailable:
            self.checks = []
        counts = {s: sum(c["status"] == s for c in self.checks) for s in ("pass", "fail")}
        if not self.unavailable and [c["id"] for c in self.checks] != list(CHECK_IDS):
            self.unavailable.append("internal error: check contract")
        verdict = "unavailable" if self.unavailable else "regression" if counts["fail"] else "pass"
        return {"schema": SCHEMA, "build": self.build, "verdict": verdict, "files": self.files,
                "feature_names": sorted(getattr(self, "names", ())), "checks": self.checks, "counts": counts,
                "unavailable": self.unavailable}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--build", choices=("58", "79"))
    ap.add_argument("src")
    a = ap.parse_args(argv)
    doc = Check(a.src, a.build).run().doc()
    json.dump(doc, sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write("\n")
    return {"pass": 0, "regression": 1}.get(doc["verdict"], 2)


if __name__ == "__main__":
    sys.exit(main())
