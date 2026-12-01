"""Verify the one submitted RAM image before allowing the sender to proceed."""
import hashlib
import inspect
import os
import signal
import subprocess


SENDER_SHA256 = "cf7c6cf64aad2006a1f0fdd19b5c48f1d30bb8ecf62a47fa033cc4d0b786d268"


def with_readback(source):
    """Add a checked image comparison to the pinned sender at its existing upload."""
    if hashlib.sha256(source).hexdigest() != SENDER_SHA256:
        raise ValueError("Unqualified sender revision")
    upload = "    u.compressed_writemem(staged, image, True)\n"
    text = source.decode("utf-8")
    if text.count(upload) != 1:
        raise ValueError("Unqualified upload call site")
    anchor = "def stage_t6050(image, footprint):"
    if text.count(anchor) != 1:
        raise ValueError("Unqualified board-specific entry point")
    text = text.replace(anchor, "import hashlib\n\n" + inspect.getsource(verify_submitted) + "\n\n" + anchor)
    return text.replace(upload, upload +
                        '    submitted_sha256 = verify_submitted(iface.readmem, staged, image)\n' +
                        '    print(f"USB1 full staged image verified: {len(image)} bytes {submitted_sha256}", flush=True)\n')


def verify_submitted(read, start, submitted):
    if not 0 < len(submitted) <= 32 * 1024**2:
        raise ValueError("Unqualified transfer size")
    checksum = hashlib.sha256()
    step = 64 * 1024
    for offset in range(0, len(submitted), step):
        expected = submitted[offset:offset + step]
        actual = read(start + offset, len(expected))
        if actual != expected:
            raise ValueError("Submitted image readback differs")
        checksum.update(actual)
    return checksum.hexdigest()


def run_once(argv, deadline, **kwargs):
    """One child process group, one deadline, no reconnect or retry."""
    with subprocess.Popen(argv, start_new_session=True, **kwargs) as child:
        try:
            return child.wait(timeout=deadline)
        except BaseException:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait()
            raise
