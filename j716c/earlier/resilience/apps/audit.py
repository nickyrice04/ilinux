"""Check a small, fixed list of reviewed entry points without running them."""
import hashlib
import os
from pathlib import Path
import stat
import sys

ROOT = Path(__file__).resolve().parents[3]
LOCAL = Path.home() / '.local'
BIN = LOCAL / 'bin'
# A matching digest establishes that the reviewed text/archive is unchanged.
# This check covers neither external native libraries nor the operating system.
REVIEWED = {
    'play': '5d3a82122ef0ebbf675b2283245ffedbaa0d5aafd8b5f01e662f1372f520e36c',
    'studio': '64503c38dc0b118c9dc75940c7bc7e4e07820f699122c571e80710ad1f330fef',
    'shots': '9f1905c2a68c7f6fe7201bc08e03f7b101a46ca42ba4d0683212523c7eff85ee',
    'media': '62035d6577a8f706b2b4be07244954c679b75d617bfafb27f2ca3b33c1e217e4',
    'filter': '8810625115058139957c4a6ad9abfae0dc18a68499e24c14845000761dfbd9b3',
    'export': '30bb42859ad2b31fa2e957172d976d7c867fcbbc2d86a3513b9aa1457fea5235',
    'qwen': 'c3b0e94a4234512410775aae1e9303644c1ba25a91cc00d0f15107c935b5e6a7',
    'qwen-long': 'a4fe0734a89b5b3a5c3a40627356c83b9dac3eb8d2f90546d561d4686e11cef1',
    'qwen4': '892a0a4f239f24bff7bfd485f32c2678c80f2923573cdfbf7c3d67be98ac90a4',
    'qwen4-fast': '05b8eefefaf14ff0e7fff9096b85bcef147e2513f25af1650425b1576a19e93f',
    'qwen4-read': '19fbdbee4e10967d093f4279eede6e194d7af9a24b33190e668c19262edefce4',
}
FILES = {BIN / ('eyelinux-' + name): pin for name, pin in REVIEWED.items()}
FILES.update({
    LOCAL / 'share/eyelinux-play/adaptive.lua': '0183843c4827eb8c30b0fcac5a99994f3cb286d5d2b3a5ac64e806a38ccff8cf',
    ROOT / 'qwen/qwen.py': 'a60a1503f0e32ee363ea349913fcac2c70285778208afabdcbd376fb2ee4f236',
    ROOT / 'qwen/worker.py': '8e0e997eccc8ee1e1fe3f7bc966f1cd42fc79ac1270e4068b53e1f3bd8258bfd',
    ROOT / 'summit/gguf/client/ask.py': '5a76c736c837964d5fb7865f94bf2e4da9bfab2a9bffb07c42a534b72fc8b927',
    ROOT / 'summit/gguf/reader/read_text.py': '43e942e74401e4f2aa2faed069cec912a4f2c2f2c76c09023479ec940ff55289',
    ROOT / 'summit/gguf/prefix/ask.py': 'c4dcda24dbfd585e373506e91acc46ca3df9211ee9cb87539b080588b0cb3a6d',
})


def matches(path, expected):
    limit = 128 << 10
    try:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= limit:
            return False
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, 'rb') as source:
            if not os.path.samestat(before, os.fstat(fd)):
                return False
            data = source.read(limit + 1)
            return len(data) == before.st_size and hashlib.sha256(data).hexdigest() == expected
    except OSError:
        return False


def main():
    changes = [path for path, pin in FILES.items() if not matches(path, pin)]
    print(f'{len(FILES)-len(changes)}/{len(FILES)} reviewed files match.')
    for path in changes:
        print(f'Review needed for {path}')
    return int(bool(changes))


if __name__ == '__main__':
    sys.exit(main())
