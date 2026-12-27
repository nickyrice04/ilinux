#!/usr/bin/python3 -IB
"""Regenerate patches/*.patch from the read-only Hyprland v0.56.2 sources in summit/cutout/lab/hypr.

Every edit is an exact, unique string replacement on an in-memory copy; nothing outside
summit/resilience/keymap is written. `make_patches.py check` regenerates in memory and compares with the
committed patch files (exit 1 on any difference).
"""
import difflib
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
LAB = HERE.parents[1] / 'cutout/lab/hypr'
PATCHES = HERE / 'patches'

# The lab copy is byte-identical to upstream tag v0.56.2 (checked against raw.githubusercontent.com on
# 2026-12-21); these pins make the patches refuse any other base.
BASE = {
    'src/helpers/MiscFunctions.hpp': '084844f04b5b',
    'src/helpers/MiscFunctions.cpp': '065418241a3b',
    'src/protocols/InputMethodV2.cpp': 'a1f5f7827fa4',
    'src/devices/IKeyboard.cpp': '8a800efe9baa',
    'src/protocols/core/Seat.cpp': 'cc23bb8b4f1e',
}

HELPER_DECL = (
    "bool                                    allocateSHMFilePair(size_t size, Hyprutils::OS::CFileDescriptor& rw_fd_ptr, "
    "Hyprutils::OS::CFileDescriptor& ro_fd_ptr);\n",
    "bool                                    allocateSHMFilePair(size_t size, Hyprutils::OS::CFileDescriptor& rw_fd_ptr, "
    "Hyprutils::OS::CFileDescriptor& ro_fd_ptr);\n"
    "bool                                    writeSHMFile(int fd, const char* data, size_t len);\n",
)

HELPER_INCLUDE = ("#include <fcntl.h>\n#include <iomanip>\n", "#include <fcntl.h>\n#include <unistd.h>\n#include <iomanip>\n")

HELPER_DEF = (
    """    rw_fd_ptr = std::move(fd);
    ro_fd_ptr = std::move(ro_fd);
    return true;
}
""",
    """    rw_fd_ptr = std::move(fd);
    ro_fd_ptr = std::move(ro_fd);
    return true;
}

// Fill (part of) a file made by allocateSHMFile or allocateSHMFilePair with pwrite instead of storing through a
// shared mapping. tmpfs allocates pages lazily, so a store into a mapping of the sparse file raises SIGBUS when
// the filesystem is full; a write reports the error (ENOSPC) instead. Retries EINTR and short writes, never writes
// past len and gives up when a write makes no progress. The file offset is not changed. Sets errno on failure.
bool writeSHMFile(int fd, const char* data, size_t len) {
    size_t done = 0;
    while (done < len) {
        const ssize_t ret = pwrite(fd, data + done, len - done, sc<off_t>(done));
        if (ret < 0) {
            if (errno == EINTR)
                continue;
            return false;
        }

        if (ret == 0 || sc<size_t>(ret) > len - done) {
            errno = EIO;
            return false;
        }

        done += sc<size_t>(ret);
    }

    return true;
}
""",
)

# The keyboard paths now read errno themselves; include it instead of relying on a transitive include.
CERRNO = ('#include <cstring>\n', '#include <cerrno>\n#include <cstring>\n')

IME = (
    """    if (keyboard == m_lastKeyboard)
        return;

    m_lastKeyboard = keyboard;

    auto keymapFD = allocateSHMFile(keyboard->m_xkbKeymapV1String.length() + 1);
    if UNLIKELY (!keymapFD.isValid()) {
        LOGM(Log::ERR, "Failed to create a keymap file for keyboard grab");
        return;
    }

    void* data = mmap(nullptr, keyboard->m_xkbKeymapV1String.length() + 1, PROT_READ | PROT_WRITE, MAP_SHARED, keymapFD.get(), 0);
    if UNLIKELY (data == MAP_FAILED) {
        LOGM(Log::ERR, "Failed to mmap a keymap file for keyboard grab");
        return;
    }

    memcpy(data, keyboard->m_xkbKeymapV1String.c_str(), keyboard->m_xkbKeymapV1String.length());
    munmap(data, keyboard->m_xkbKeymapV1String.length() + 1);

    m_resource->sendKeymap(WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1, keymapFD.get(), keyboard->m_xkbKeymapV1String.length() + 1);
""",
    """    if (keyboard == m_lastKeyboard)
        return;

    auto keymapFD = allocateSHMFile(keyboard->m_xkbKeymapV1String.length() + 1);
    if UNLIKELY (!keymapFD.isValid()) {
        LOGM(Log::ERR, "Failed to create a keymap file for keyboard grab");
        return;
    }

    // Write the keymap and its trailing NUL instead of copying it through a shared mapping: on a full tmpfs the
    // copy raises SIGBUS. On failure nothing is sent, keymapFD is closed on return and a later call retries.
    if UNLIKELY (!writeSHMFile(keymapFD.get(), keyboard->m_xkbKeymapV1String.c_str(), keyboard->m_xkbKeymapV1String.length() + 1)) {
        const int err = errno; // LOGM formats other text first
        LOGM(Log::ERR, "Failed to write a keymap file for keyboard grab: {}", strerror(err));
        return;
    }

    m_lastKeyboard = keyboard;

    m_resource->sendKeymap(WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1, keymapFD.get(), keyboard->m_xkbKeymapV1String.length() + 1);
""",
)

KBD = (
    """    } else {
        auto keymapFDDest   = mmap(nullptr, m_xkbKeymapString.length() + 1, PROT_READ | PROT_WRITE, MAP_SHARED, rw.get(), 0);
        auto keymapV1FDDest = mmap(nullptr, m_xkbKeymapV1String.length() + 1, PROT_READ | PROT_WRITE, MAP_SHARED, rwV1.get(), 0);
        rw.reset();
        rwV1.reset();

        if (keymapFDDest == MAP_FAILED || keymapV1FDDest == MAP_FAILED) {
            Log::logger->log(Log::ERR, "IKeyboard: failed to mmap a shm pair for the keymap");
            ro.reset();
            roV1.reset();
        } else {
            memcpy(keymapFDDest, m_xkbKeymapString.c_str(), m_xkbKeymapString.length());
            munmap(keymapFDDest, m_xkbKeymapString.length() + 1);
            m_xkbKeymapFD = std::move(ro);
            memcpy(keymapV1FDDest, m_xkbKeymapV1String.c_str(), m_xkbKeymapV1String.length());
            munmap(keymapV1FDDest, m_xkbKeymapV1String.length() + 1);
            m_xkbKeymapV1FD = std::move(roV1);
""",
    """    } else {
        // Write both keymaps and their trailing NULs instead of copying them through shared mappings: on a full tmpfs
        // the copies raise SIGBUS. On failure no keymap fd is kept, so nothing is sent.
        const bool written = writeSHMFile(rw.get(), m_xkbKeymapString.c_str(), m_xkbKeymapString.length() + 1) &&
            writeSHMFile(rwV1.get(), m_xkbKeymapV1String.c_str(), m_xkbKeymapV1String.length() + 1);
        const int  err = errno;
        rw.reset();
        rwV1.reset();

        if (!written) {
            Log::logger->log(Log::ERR, "IKeyboard: failed to write the keymap shm files: {}", strerror(err));
            ro.reset();
            roV1.reset();
        } else {
            m_xkbKeymapFD   = std::move(ro);
            m_xkbKeymapV1FD = std::move(roV1);
""",
)

SEAT = (
    """    if (keymap == m_lastKeymap)
        return;

    m_lastKeymap = keymap;
""",
    """    if (keymap == m_lastKeymap)
        return;

    // No keymap file (creating or writing it failed): an invalid fd cannot be marshalled and would disconnect the
    // client. Keep the previous keymap; a later keymap update is sent normally.
    if UNLIKELY (!fd.isValid()) {
        LOGM(Log::ERR, "No keymap file to send (creating or writing it failed), not sending a keymap");
        return;
    }

    m_lastKeymap = keymap;
""",
)

SERIES = [
    ('0001-helpers-inputmethodv2-write-the-grab-keymap-with-a-checked-write.patch',
     'Subject: [PATCH 1/2 EXPERIMENTAL] helpers, inputmethodv2: write the grab keymap with a checked write\n\n'
     'CInputMethodKeyboardGrabV2::sendKeyboardData copies the keymap into a MAP_SHARED mapping of a sparse,\n'
     'unlinked /dev/shm file made by allocateSHMFile (ftruncate only). tmpfs allocates the pages on the first\n'
     'store, so when the shared tmpfs is full the memcpy faults and the compositor dies with SIGBUS\n'
     '(BUS_ADRERR at the first byte of the mapping). Seen once after another process had filled the shared\n'
     '/dev/shm.\n\n'
     'Add writeSHMFile(), a bounded pwrite loop that retries EINTR and short writes, never writes past the\n'
     'requested length, treats a write without progress as EIO and leaves the file offset alone, and use it\n'
     'for the keymap and its trailing NUL. On failure the error is logged, no keymap, modifiers or repeat\n'
     'info are sent, the descriptor is closed on return, and the keyboard is not remembered so that a later\n'
     'call can retry. On success the file contents, size, offset, descriptor and events are unchanged.\n',
     {'src/helpers/MiscFunctions.hpp': [HELPER_DECL],
      'src/helpers/MiscFunctions.cpp': [HELPER_INCLUDE, HELPER_DEF],
      'src/protocols/InputMethodV2.cpp': [CERRNO, IME]}),
    ('0002-keyboard-seat-checked-keymap-writes-and-no-invalid-fd-delivery.patch',
     'Subject: [PATCH 2/2 EXPERIMENTAL] keyboard, seat: checked keymap writes, no invalid keymap fd delivery\n\n'
     'IKeyboard::updateKeymapFD fills the keymap shm pair through MAP_SHARED mappings in the same way and\n'
     'can raise SIGBUS on a full tmpfs; it also leaks one mapping when only the other mmap fails. Use\n'
     'writeSHMFile() for both keymaps (with their trailing NULs) through the read-write descriptors before\n'
     'they are closed; on failure keep no keymap descriptor, as the existing allocation failure path does.\n\n'
     'CWLKeyboardResource::sendKeymap then sent fd -1: libwayland cannot dup it, the event fails to marshal\n'
     'and the client is disconnected. Do not send a keymap without a valid descriptor, and do not record it\n'
     'as sent, so the next keymap update is delivered. CEis::getKeymap already skips fd -1.\n',
     {'src/devices/IKeyboard.cpp': [CERRNO, KBD],
      'src/protocols/core/Seat.cpp': [SEAT]}),
]


def short_sha(text):
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def edited(path, edits):
    text = (LAB / path).read_text()
    want = BASE[path]
    if want and short_sha(text) != want:
        raise SystemExit(f'{path}: base is not v0.56.2 ({short_sha(text)} != {want})')
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f'{path}: edit anchor found {text.count(old)} times')
        text = text.replace(old, new, 1)
    return (LAB / path).read_text(), text


def render(name, header, files):
    out = [header, '---\n']
    for path, edits in files.items():
        a, b = edited(path, edits)
        out += difflib.unified_diff(a.splitlines(True), b.splitlines(True), f'a/{path}', f'b/{path}', n=3)
    return ''.join(out)


def main(argv):
    mode = argv[0] if argv else 'write'
    bad = 0
    for name, header, files in SERIES:
        text = render(name, header, files)
        p = PATCHES / name
        if mode == 'check':
            same = p.is_file() and p.read_text() == text
            print(('ok    ' if same else 'DIFFER'), name)
            bad += not same
        elif mode == 'write':
            PATCHES.mkdir(exist_ok=True)
            p.write_text(text)
            print('wrote', name, short_sha(text))
        else:
            raise SystemExit(__doc__)
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main(sys.argv[1:])
