#!/usr/bin/python3 -IB
# SPDX-License-Identifier: MIT
"""Compile and load cost of Blender's startup scripts, without starting Blender.

Modules are only turned into code objects. None is executed. Compiled files go to a
temporary folder here and are deleted. Run under the shared one-core limits.
  measure.py TREE REPEATS > measured.json
"""
import ast
import hashlib
import importlib.machinery
import importlib.util
import json
import marshal
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bytecode

ADDONS = ("io_anim_bvh", "io_curve_svg", "io_mesh_uv_layout", "io_scene_fbx", "io_scene_gltf2", "cycles",
          "pose_library", "bl_pkg")
ARMS = ("source", "timestamp", "checked", "unchecked")


def listed(path):
    for node in ast.parse(path.read_bytes()).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "_modules":
            return ast.literal_eval(node.value)
    raise ValueError(path)


def find(name, roots):
    for root in roots:
        base = root.joinpath(*name.split("."))
        for path in (base / "__init__.py", base.with_name(base.name + ".py")):
            if path.is_file() and not path.is_symlink():
                return path
    return None


def imports(path, name):
    """Module-level imports, including those inside try and if blocks. Function bodies are left out."""
    package = name if path.name == "__init__.py" else name.rpartition(".")[0]
    queue = list(ast.parse(path.read_bytes()).body)
    while queue:
        node = queue.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(node, ast.If) and "TYPE_CHECKING" in ast.dump(node.test):
            queue.extend(node.orelse)
            continue
        if isinstance(node, ast.Import):
            for item in node.names:
                yield item.name
        elif isinstance(node, ast.ImportFrom):
            parent = package.split(".")[:len(package.split(".")) - node.level + 1] if node.level else []
            base = ".".join([*parent, *([node.module] if node.module else [])])
            yield base
            for item in node.names:
                yield base + "." + item.name
        else:
            queue.extend(child for child in ast.iter_child_nodes(node) if isinstance(child, ast.stmt)
                         or isinstance(child, ast.ExceptHandler))


def closure(names, roots):
    import _imp
    found, queue = {}, list(names)
    while queue:
        name = queue.pop()
        parts = name.split(".")
        for size in range(1, len(parts) + 1):
            part = ".".join(parts[:size])
            if part in found or _imp.is_frozen(part):
                continue
            path = find(part, roots)
            if path is None:
                continue
            found[part] = path
            queue.extend(imports(path, part))
    return found


def child(prefix, listing):
    rows = json.loads(Path(listing).read_bytes())
    sys.dont_write_bytecode = True
    sys.pycache_prefix = None if prefix == "-" else prefix
    compiles = []
    sys.addaudithook(lambda event, _: compiles.append(1) if event == "compile" else None)
    cpu, wall = time.process_time(), time.perf_counter()
    for name, path in rows:
        importlib.machinery.SourceFileLoader(name, path).get_code(name)
    print(json.dumps([1e3 * (time.perf_counter() - wall), 1e3 * (time.process_time() - cpu), len(compiles)]))


def main(tree, repeats):
    os.umask(0o077)
    tree = Path(tree)
    scripts = tree / "usr/share/blender/scripts"
    roots = [tree / "usr/lib/python3.14", tree / "usr/lib/python3/dist-packages", scripts / "modules",
             scripts / "startup", scripts / "addons_core"]
    declared = {f"{pack}.{name}": find(f"{pack}.{name}", roots) for pack in ("bl_ui", "bl_operators")
                for name in listed(scripts / "startup" / pack / "__init__.py")}
    declared.update({path.stem: path for path in (scripts / "startup").glob("*.py")})
    declared.update({pack: scripts / "startup" / pack / "__init__.py" for pack in ("bl_ui", "bl_operators")})
    declared = {name: path for name, path in declared.items() if path}
    static = closure([*declared, "bpy", "_bpy_types", "addon_utils", *ADDONS], roots)
    result = dict(modules={}, arms={}, order="each arm once per round, order reversed every other round",
                  python=sys.version.split()[0], cpus=sorted(os.sched_getaffinity(0)), nice=os.nice(0), repeats=repeats)
    with tempfile.TemporaryDirectory(dir=HERE) as temp:
        temp = Path(temp)
        for label, group in (("declared", declared), ("static", static)):
            size = 0
            for path in set(group.values()):
                source = path.read_bytes()
                code = compile(source, str(path), "exec", dont_inherit=True, optimize=0)
                body, info = marshal.dumps(code), path.stat()
                size += len(body) + 16
                heads = dict(
                    timestamp=(0).to_bytes(4, "little") + (int(info.st_mtime) & 0xffffffff).to_bytes(4, "little")
                    + (info.st_size & 0xffffffff).to_bytes(4, "little"),
                    checked=(3).to_bytes(4, "little") + importlib.util.source_hash(source),
                    unchecked=(1).to_bytes(4, "little") + importlib.util.source_hash(source))
                if marshal.loads(body) != code:
                    raise ValueError("Loaded code differs")
                for arm, head in heads.items():
                    target = temp / arm / bytecode.place(path)
                    if not target.exists():
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes(bytecode.MAGIC + head + body)
            result["modules"][label] = dict(files=len(set(group.values())), compiled_bytes=size,
                                            source_bytes=sum(p.stat().st_size for p in set(group.values())))
            listing = temp / (label + ".json")
            listing.write_text(json.dumps(sorted({str(p): (n, str(p)) for n, p in group.items()}.values())))
            samples = {arm: [] for arm in ARMS}
            for turn in range(repeats + 1):
                for arm in ARMS if turn % 2 else reversed(ARMS):
                    row = json.loads(subprocess.run(
                        [sys.executable, "-IBS", __file__, "child", "-" if arm == "source" else str(temp / arm),
                         str(listing)], capture_output=True, check=True, timeout=40).stdout)
                    if turn:            # the first round only fills the page cache
                        samples[arm].append(row)
            result["arms"][label] = {arm: dict(
                wall_ms=round(statistics.median(r[0] for r in rows), 2),
                wall_range=[round(min(r[0] for r in rows), 2), round(max(r[0] for r in rows), 2)],
                cpu_ms=round(statistics.median(r[1] for r in rows), 2), compiles=rows[0][2])
                for arm, rows in samples.items()}
    groups = {}
    for name, path in static.items():
        key = "/".join(path.relative_to(tree / "usr").parts[1:4]) if "scripts" in path.parts else path.relative_to(tree / "usr").parts[1]
        groups[key] = groups.get(key, 0) + path.stat().st_size
    result["static_source_bytes_by_folder"] = groups
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "child":
        child(sys.argv[2], sys.argv[3])
    else:
        main(sys.argv[1], int(sys.argv[2]))
