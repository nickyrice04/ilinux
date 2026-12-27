#!/usr/bin/python3 -IB
"""Turn launch traces (lab/files.py) into the lists that launch-readahead reads. Orca was running, so its list comes from what it has open.
usage: make-lists.py TRACEFOLDER OUTFOLDER"""
import datetime, os, re, sys
src, out = sys.argv[1:]; home = os.path.expanduser("~"); os.makedirs(out, exist_ok=True)
KEEP = ("/usr/", "/etc/fonts/", "/etc/gtk", f"{home}/.cache/mesa_shader_cache/", f"{home}/.cache/gtk-4.0/", f"{home}/.config/chromium/", f"{home}/.local/share/icons/", f"{home}/.local/share/mime/", f"{home}/.local/share/fonts/", f"{home}/.local/share/nautilus-python/", f"{home}/.local/opt/orca/", f"{home}/.local/share/mise/")
DROP = re.compile(r"\.(log|tmp|lock)$|/(LOCK|LOG|LOG\.old|CURRENT|Singleton\w+)$|/BrowserMetrics|/Crash Reports/|/Sessions/|/etc/chromium/policies|LevelDB|/Local Storage/|/IndexedDB/|/Session Storage/|_store/|/\d{6}\.(ldb|log)$|MANIFEST-\d+$")
def stable_name(path):
    # /proc/maps usually contains the fully versioned target of the loader's
    # symlink. Keep at least the major version and prove inode identity.
    if not re.fullmatch(r"/usr/lib/[^/]+\.so\.\d+(\.\d+)+", path):
        return path
    base, version = path.rsplit(".so.", 1)
    parts = version.split(".")
    for n in range(1, len(parts)):
        link = base + ".so." + ".".join(parts[:n])
        try:
            if os.path.samefile(link, path):
                return link
        except OSError:
            continue
    return path


def write(order, name, files):
    files = sorted({stable_name(f) for f in files if f.startswith(KEEP) and not DROP.search(f) and os.path.isfile(f) and os.access(f, os.R_OK) and os.path.getsize(f)})
    with open(f"{out}/{order}-{name}.list", "w") as manifest:
        manifest.write(f"# files {name} opens at launch, list generated {datetime.date.today()}\n")
        manifest.writelines((f"~{f[len(home):]}" if f.startswith(home) else f) + "\n" for f in files)
    print(f"{name:9} {len(files):4} files {sum(os.path.getsize(f) for f in files) >> 20:5} MiB")
for order, name in (("10", "chatgpt"), ("20", "chromium"), ("30", "foot"), ("40", "claude"), ("60", "nautilus")): write(order, name, open(f"{src}/files-{name}.txt").read().split("\n"))
orca = set()
for p in filter(str.isdigit, os.listdir("/proc")):
    try:
        if "orca-ide" not in os.readlink(f"/proc/{p}/exe"): continue
        orca |= {l.split(None, 5)[5].strip() for l in open(f"/proc/{p}/maps") if l.count("/") and len(l.split(None, 5)) == 6}
        orca |= {os.readlink(f"/proc/{p}/fd/{f}") for f in os.listdir(f"/proc/{p}/fd")}
    except OSError: continue
write("50", "orca", orca)
