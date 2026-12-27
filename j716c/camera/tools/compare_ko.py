"""Compare two kernel modules section by section, symbol by symbol. Reads files only.
   compare_ko.py A.ko B.ko"""
import hashlib, struct, sys
MAGIC = b"~Module signature appended~\n"


# Address bits the kernel fills in when it loads the module, by relocation type. Their stored value means nothing.
FILLED = {275: 0x60ffffe0, 276: 0x60ffffe0, 277: 0x003ffc00, 278: 0x003ffc00, 284: 0x003ffc00, 285: 0x003ffc00,
          286: 0x003ffc00, 299: 0x003ffc00, 282: 0x03ffffff, 283: 0x03ffffff}


class Ko:
    def __init__(self, path):
        d = open(path, "rb").read()
        self.signed = d.endswith(MAGIC)
        if self.signed:
            info = d[-len(MAGIC) - 12:-len(MAGIC)]
            d = d[:-len(MAGIC) - 12 - struct.unpack(">I", info[8:])[0]]
        self.d, self.size = d, len(d)
        shoff, = struct.unpack_from("<Q", d, 40)
        num, strx = struct.unpack_from("<HH", d, 60)
        raw = [struct.unpack_from("<IIQQQQIIQQ", d, shoff + 64 * i) for i in range(num)]
        names = d[raw[strx][4]:raw[strx][4] + raw[strx][5]]
        self.sec, self.order = {}, []
        for i, s in enumerate(raw):
            n = names[s[0]:names.index(b"\0", s[0])].decode()
            self.sec[n] = dict(i=i, type=s[1], flags=s[2], off=s[4], size=s[5], link=s[6], info=s[7], align=s[8],
                               data=b"" if s[1] == 8 else d[s[4]:s[4] + s[5]])
            self.order.append(n)
        t, st = self.sec[".symtab"], self.sec[".strtab"]["data"]
        self.sym = []
        for o in range(0, t["size"], 24):
            nm, inf, oth, shn, val, sz = struct.unpack_from("<IBBHQQ", t["data"], o)
            sect = {0: "UNDEF", 0xfff1: "ABS"}.get(shn) or (self.order[shn] if shn < num else str(shn))
            self.sym.append((st[nm:st.index(b"\0", nm)].decode(), inf & 15, inf >> 4, sect, val, sz))

    def relocs(self, name):
        """(offset, type, what it points at, addend). Section symbols and names, never symbol numbers."""
        out = []
        for o in range(0, self.sec[name]["size"], 24):
            off, info, add = struct.unpack_from("<QQq", self.sec[name]["data"], o)
            s = self.sym[info >> 32]
            out.append((off, info & 0xffffffff, s[0] or s[3], add))
        return out

    def undefined(self):
        return sorted(s[0] for s in self.sym if s[3] == "UNDEF" and s[0])

    def funcs(self):
        return {s[0]: (s[3], s[4], s[5]) for s in self.sym if s[1] == 2}

    def modinfo(self):
        return [x.decode() for x in self.sec[".modinfo"]["data"].split(b"\0") if x]


def main(a, b):
    A, B = Ko(a), Ko(b)
    print(f"A {a}\n  {A.size} bytes without signature, signed: {A.signed}\nB {b}\n  {B.size} bytes without signature, signed: {B.signed}")
    print("sha256 without signature:", hashlib.sha256(A.d).hexdigest()[:16], hashlib.sha256(B.d).hexdigest()[:16],
          "IDENTICAL FILES" if A.d == B.d else "files differ")
    print("section order:", "same" if A.order == B.order else [x for x in A.order if x not in B.order] + ["|"] + [x for x in B.order if x not in A.order])
    same, diff = [], []
    for n in A.order:
        if n not in B.sec or not n:
            continue
        x, y = A.sec[n], B.sec[n]
        eq = (x["type"], x["flags"], x["size"], x["align"], x["data"]) == (y["type"], y["flags"], y["size"], y["align"], y["data"])
        (same if eq else diff).append(n)
    print(f"byte-identical sections ({len(same)}):", " ".join(same))
    print(f"different sections ({len(diff)}):")
    for n in diff:
        x, y = A.sec[n], B.sec[n]
        extra = ""
        if x["type"] == 4:
            extra = "  relocations by name: " + ("same" if A.relocs(n) == B.relocs(n) else "DIFFER")
        elif x["size"] == y["size"]:
            extra = f"  {sum(p != q for p, q in zip(x['data'], y['data']))} bytes differ"
        print(f"  {n:<32} {x['size']:>7} {y['size']:>7}{extra}")
    print("symbols needed from the kernel and other modules:", len(A.undefined()), len(B.undefined()),
          "same" if A.undefined() == B.undefined() else sorted(set(A.undefined()) ^ set(B.undefined())),
          "| from the neural engine driver:", [x for x in B.undefined() if "ane" in x])
    fa, fb = A.funcs(), B.funcs()
    print("functions:", len(fa), len(fb), "only in A:", sorted(set(fa) - set(fb)), "only in B:", sorted(set(fb) - set(fa)))

    def body(K, f):
        s, v, z = f
        r = [(o - v, t, w, ad) for o, t, w, ad in K.relocs(".rela" + s) if v <= o < v + z] if ".rela" + s in K.sec else []
        code = bytearray(K.sec[s]["data"][v:v + z])
        for o, t, _, _ in r:
            if t in FILLED:
                struct.pack_into("<I", code, o, struct.unpack_from("<I", code, o)[0] & ~FILLED[t] & 0xffffffff)
        # Direct calls inside the module: compare the function called, not how far away it is.
        filled = {o for o, _, _, _ in r}
        for o in range(0, z - 3, 4):
            w, = struct.unpack_from("<I", code, o)
            if w & 0x7c000000 != 0x14000000 or o in filled:
                continue
            d = (w & 0x3ffffff) - ((w & 0x2000000) << 1)
            to = v + o + 4 * d
            if v <= to < v + z:
                continue
            name = [k for k, (ks, kv, kz) in K.funcs().items() if ks == s and kv <= to < kv + kz]
            at = K.funcs()[name[0]][1] if name else 0
            struct.pack_into("<I", code, o, w & 0xfc000000)
            r.append((o, "call", name[0] if name else "?", to - at))
        return bytes(code), r

    changed = []
    for n in sorted(set(fa) & set(fb)):
        (ca, ra), (cb, rb) = body(A, fa[n]), body(B, fb[n])
        if ca == cb and ra == rb:
            continue
        if ca == cb and [(o, t, w) for o, t, w, _ in ra] == [(o, t, w) for o, t, w, _ in rb]:
            changed.append((n, "same code, only data or function offsets moved"))
        else:
            changed.append((n, f"code differs, {fa[n][2]} -> {fb[n][2]} bytes"))
    real = [c for c in changed if c[1].startswith("code")]
    print(f"functions with the same code: {len(set(fa) & set(fb)) - len(real)}; moved offsets only: {len(changed) - len(real)}")
    print("functions with different code:", real or "none")
    ma, mb = A.modinfo(), B.modinfo()
    print("modinfo:", "same" if ma == mb else f"only A {sorted(set(ma) - set(mb))}  only B {sorted(set(mb) - set(ma))}")
    print("vermagic:", [x for x in mb if x.startswith("vermagic")], "depends:", [x for x in mb if x.startswith("depends")])


if __name__ == "__main__":
    main(*sys.argv[1:3])
