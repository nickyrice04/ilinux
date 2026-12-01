#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the existing staging, readback and mocked Recovery tests on the rendered RAM2 tools."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from unittest.mock import patch
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
prepare = runpy.run_path(str(HERE / "prepare.py"))
ROOT, BASE = prepare["ROOT"], prepare["BASE"]


def run(classifier, candidate):
    if classifier is not None:
        classifier = classifier.resolve(strict=True)
        if (ROOT / "build" not in classifier.parents or
                hashlib.sha256(classifier.read_bytes()).hexdigest() != prepare["M5_HELPER"]):
            raise ValueError("Expected the reviewed M5 RAM2 classifier")
    if prepare["render"]("enroll_recovery_v3.sh") != (HERE / "enroll_recovery.sh").read_bytes():
        raise ValueError("Published Recovery copy differs from the reviewed rendering")
    command = (HERE / "recovery-command.txt").read_text()
    writer_hash = hashlib.sha256((HERE / "enroll_recovery.sh").read_bytes()).hexdigest()
    path = "0063d331aad5d8ea0f7c0543256c58b29510074e/tools/ram2-enrollment/enroll_recovery.sh"
    if len(command.splitlines()) != 1 or writer_hash not in command or path not in command:
        raise ValueError("One-paste transport must pin the reviewed script and immutable URL")
    subprocess.run(["/bin/bash", "-n", "-c", command], check=True)
    spec = importlib.util.spec_from_file_location("mock_transport", BASE / "test_recovery_transport_v2.py")
    transport = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(transport)
    with patch.multiple(transport, COMMAND=command, REVIEWED_SHA=writer_hash):
        transport.RecoveryTransportTests().test_transport_refusals_and_exact_invocation()
    with tempfile.TemporaryDirectory(dir=ROOT / "build", prefix="ram2-fixtures-") as tmp:
        tmp = Path(tmp)
        for name in prepare["PINS"]:
            (tmp / name).write_bytes(prepare["render"](name))
        # V3's differential test also compares the previous revision with the same image identity.
        names = ["enroll_recovery_v2.sh", "test_enroll_recovery_v3.py", "test_stage_candidate.py",
                 "test_verify_selected.py", "test_classifier.py"]
        for name in names:
            source = (BASE / name).read_text().replace("RAM1", "RAM2").replace("ram1", "ram2")
            (tmp / name).write_text(source.replace(prepare["RAM1"], prepare["RAM2"]))
        subprocess.run(["/bin/bash", "-n", tmp / "enroll_recovery_v3.sh"], check=True)
        for name in names[1:4]:
            subprocess.run([sys.executable, "-I", "-B", tmp / name, "-q"], check=True)
        if classifier is not None:
            subprocess.run([sys.executable, "-I", "-B", tmp / names[-1], "--classifier", classifier,
                            "--candidate", candidate, "-q"], check=True)
            old = ROOT / "build/j716c-inline-candidate-v4/job/out/aura-J716C-26B131-RAM1.PRIVATE.macho"
            result = json.loads(subprocess.check_output([classifier, "--file", old], timeout=20))
            if result["status"] != "OBSERVED" or result["exact_ram2"] is not False:
                raise ValueError("RAM2 classifier did not distinguish the old real image")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--classifier", type=Path)
    cli.add_argument("--candidate", type=Path)
    args = cli.parse_args()
    if (args.candidate is None) != (args.classifier is None):
        cli.error("Supply both M5-private inputs together")
    run(args.classifier, args.candidate)
