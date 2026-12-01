#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Reproduce RAM2's overlay and branch checks using only the pinned public Aura archive."""
import argparse
import contextlib
import hashlib
import io
import json
from pathlib import Path
import runpy
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def ordered(source, snippets):
    offset = 0
    for snippet in snippets:
        offset = source.index(snippet, offset) + len(snippet)


def review(archive):
    ram1 = runpy.run_path(str(HERE / "prepare_aura.py"))
    ram2 = runpy.run_path(str(HERE / "prepare_ram2.py"))
    catalog = json.loads((ROOT / "virtualization/jobs/097-j716c-community-graphics/sources.json").read_text())
    pin, = [s for s in catalog["sources"] if s["name"] == "aura" and s["revision"] == ram1["AURA"]]
    if archive.stat().st_size != pin["bytes"]:
        raise ValueError("Public archive size mismatch")
    data = archive.read_bytes()
    if hashlib.sha256(data).hexdigest() != pin["sha256"]:
        raise ValueError("Public archive hash mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        src = work / "src"
        src.mkdir()
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            for name in ("main.c", "fb.c", "kboot.c", "payload.c"):
                item = tar.getmember(pin["prefix"] + "/src/" + name)
                if not item.isfile():
                    raise ValueError("Expected regular public file")
                (src / name).write_bytes(tar.extractfile(item).read())
        with contextlib.redirect_stdout(io.StringIO()):
            ram1["prepare"](work)
        report = io.StringIO()
        with contextlib.redirect_stdout(report):
            ram2["prepare"](src, work)
        evidence = json.loads(report.getvalue())
        main = (src / "main.c").read_text()
        ordered(main, ["chip_id != T6050", "  AURA ENTRY", "mdelay(2000)", "01 CHECK LOADER",
                       "OS LOADER MISMATCH", "02 LOADER OK", "UNEXPECTED BOOT OPTIONS",
                       "03 PAYLOAD SCAN", "payload_run()", "16 HANDOFF PREPARED", "fb_shutdown(",
                       "next_stage.entry(next_stage.args"])
        payload = (src / "payload.c").read_text()
        ordered(payload, ["ram2_parse_config(&ram2_args", "07 CONFIG COPIED",
                          "if (!ram2_args.accepted || config_lost)", "R2 STOP CONFIG",
                          "10 START CORES", "int smp_result = smp_start_secondaries();",
                          "11 SMP INCOMPLETE", "11 SMP RETURNED OK", "12 PREPARE DT",
                          "kboot_prepare_dt(fdt)", "13 PREPARE KERNEL", "kboot_boot(kernel)"])
        kboot = (src / "kboot.c").read_text()
        ordered(kboot[kboot.index("int kboot_boot(void *kernel)"):],
                ["14 FINAL DT CHECK", "ilinux_finalize_diagnostic_dt", "FINAL DT REJECTED",
                 "smp_set_wfe_mode(true)", "15 PLACE KERNEL", "kboot_move_to_exec_window",
                 "next_stage.entry = kernel"])
        if "check_var(&p)" in payload or len(set(evidence["checkpoints"])) != 18:
            raise ValueError("Unexpected parser route or checkpoint inventory")
        try:
            ram2["prepare"](src, work)
        except ValueError as exc:
            if "Source mismatch before RAM2" not in str(exc):
                raise
        else:
            raise ValueError("A changed preimage was accepted")
        receipt = json.loads((ROOT / "native/boot/26b131-ram2-offline.json").read_text())
        if evidence != receipt["source_overlay"]:
            raise ValueError("Reproduced sources differ from the built RAM2 receipt")
        return evidence


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    print(json.dumps(review(cli.parse_args().archive), sort_keys=True))
