"""Inventory of two Apple restore packages for Mac17,6. Offline unless --fetch."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import stat
import sys
import tempfile
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'efficiency/metal'))
from image import ROOT, need, read

# SHA-256 of the ZIP64 directory with its footer, then the three metadata members.
# Pins observed over Apple HTTPS. These do not authenticate the entire IPSW.
BUILDS = {
    '25G83': ('26.6.2', 'https://updates.cdn-apple.com/2026SummerFCS/fullrestores/140-75212/A2A24B94-1FC1-45A3-93F7-C51B02AF1F4D/UniversalMac_26.6.2_25G83_Restore.ipsw',
              19772231540, 157304, 'b60c6a50f0b960fbbdd8de2d68d69c4e5fc1c5452bdecfb7d59b65bb34418b7f',
              '6151cb883e5b48d43a33d4d41956405a1cd502e0c8622319388d943e2cb804a1',
              '668675d26d42f30d38dd76e4d33dc627cf45fcf8f8ac19c4d4f97d797f964542',
              'e8ff2cdd3e8ab3a668132bf9453948b70f1863b849a6185914f54a9ec25356d3'),
    '26B123': ('27.2', 'https://updates.cdn-apple.com/2026FallFCS/c9671975-52db-4fb5-9af2-00217169ba8d/UniversalMac_27.2_26B123_Restore.ipsw',
               25595669503, 166423, '6e6f7c24c39f830ee67546b47e24d8ad303fabdc7984026509c47a195cbf4711',
               '8359a71fd7b4f9f0345ed5b3a25bcf4f6f1c41d784bb4a634b020880c06d08e4',
               '001918caf9c12bad084ef5527d6a279b50c0abd678e359e5239082e6c744e54f',
               '0fbfae04175cde81ef36d273aa280d39ffe5a54eacba8494b45a59daca462510'),
}
METADATA = ('SystemVersion.plist', 'Restore.plist', 'BuildManifest.plist')
SAVE = ('KernelCache', 'DeviceTree', 'GFX', 'Ap,GFX1Firmware', 'ANE', 'PMP',
        'AVE', 'Ap,MSRFirmware')
INDEX_ONLY = ('Ap,DCP2', 'ISP', 'Wireless1,RTKitOS', 'OS', 'Cryptex1,SystemOS', 'Cryptex1,AppOS')
LIMIT = 32 << 20


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Package:
    """Seekable HTTPS subset with a pinned local ZIP index. Never requests a full archive."""
    def __init__(self, build, fetch):
        self.version, self.url, self.size, count, pin, *self.pins = BUILDS[build]
        self.pos = self.received = 0
        self.folder = ROOT / (build + '-J716c')
        self.fetch = fetch
        for d in (ROOT, self.folder):
            if fetch and d != ROOT:
                d.mkdir(mode=0o700, exist_ok=True)
            st = d.lstat()
            need(stat.S_ISDIR(st.st_mode) and d.resolve() == d and st.st_uid == os.getuid()
                 and not st.st_mode & 0o077, 'private cache directory')
        self.base = self.size - count
        self.tail = self.cached('index.tail', count, pin, lambda: self.request(self.base, count))

    def cached(self, name, size, pin, download):
        path = self.folder / name
        need(name == path.name and 0 < size <= LIMIT, 'name or size')
        try:
            data = read(path, size)
        except FileNotFoundError:
            if not self.fetch:
                raise
        else:
            verify(data, size, pin)
            return data
        data = download()
        verify(data, size, pin)
        with tempfile.NamedTemporaryFile(dir=self.folder) as f:
            f.write(data)
            f.flush()
            os.fchmod(f.fileno(), 0o400)
            os.link(f.name, path)  # Atomic, refuses replacement.
        return data

    def request(self, off, count):
        need(self.fetch and 0 < count <= 4 << 20 and 0 <= off <= self.size - count,
             'offline or invalid range')
        self.received += count
        need(self.received <= 48 << 20, 'package transfer cap')
        span = f'{off}-{off + count - 1}'
        req = urllib.request.Request(self.url, headers={'Range': 'bytes=' + span,
                                                       'Accept-Encoding': 'identity'})
        with urllib.request.build_opener(NoRedirect).open(req, timeout=15) as resp:
            need(resp.status == 206 and resp.url == self.url and
                 resp.getheader('Content-Range') == f'bytes {span}/{self.size}', 'range refused')
            data = resp.read(count + 1)
            need(len(data) == count, 'range length')
            return data

    def seek(self, offset, whence=0):
        self.pos = (0, self.pos, self.size)[whence] + offset
        return self.pos

    def tell(self):
        return self.pos

    def seekable(self):
        return True

    def read(self, n=-1):
        start = self.pos
        if n < 0:
            n = self.size - start
        need(0 <= n <= LIMIT and 0 <= start <= self.size - n, 'ZIP range')
        self.pos += n
        if start >= self.base:
            return self.tail[start-self.base:self.pos-self.base]
        step = 4 << 20
        return b''.join(self.request(start+i, min(step, n-i)) for i in range(0, n, step))


def verify(data, size, pin):
    digest = {64: hashlib.sha256, 96: hashlib.sha384}[len(pin)]
    need(len(data) == size and digest(data).hexdigest() == pin, 'member length or digest')


def selection(manifest):
    boards = [i for i in manifest['BuildIdentities'] if i['Info']['DeviceClass'] == 'j716cap']
    need(len(boards) == 3 and len({i['Info']['Variant'] for i in boards}) == 3 and
         all(int(i['ApBoardID'], 16) == 14 and int(i['ApChipID'], 16) == 0x6050
             for i in boards), 'board identities')
    result = {}
    for k in SAVE + INDEX_ONLY:
        items = [i['Manifest'][k] for i in boards]
        versions = {(v['Info']['Path'], v.get('Digest', b'').hex()) for v in items}
        need(len(versions) == 1, 'variants disagree on ' + k)
        result[k] = versions.pop()
    return result


def catalog(build, fetch=False):
    pkg = Package(build, fetch)
    def member(name, pin):
        i = z.getinfo(name)
        need(i.compress_size <= LIMIT and not i.flag_bits & 1, 'member limit')
        return pkg.cached(Path(name).name, i.file_size, pin, lambda: z.read(name))

    with zipfile.ZipFile(pkg) as z:
        need(len(z.namelist()) == len(z.NameToInfo), 'duplicate member')
        for name, pin in zip(METADATA, pkg.pins, strict=True):
            info = plistlib.loads(member(name, pin))
            need((info['ProductVersion'], info['ProductBuildVersion']) == (pkg.version, build),
                 'wrong release')
            if name == 'Restore.plist':
                need(any((d.get('BoardConfig'), d.get('BDID'), d.get('Platform')) ==
                         ('j716cap', 14, 't6050') for d in info['DeviceMap']), 'board map')
        need('Mac17,6' in info['SupportedProductTypes'], 'model')
        targets = selection(info)
        del info
        rows = {}
        for key, (path, pin) in targets.items():
            i = z.getinfo(path)
            row = dict(path=path, size=i.file_size, cached=key in SAVE)
            if key in SAVE:
                need(len(pin) == 96, 'missing manifest digest')
                data = member(path, pin)
                row.update(sha384=pin, sha256=hashlib.sha256(data).hexdigest())
                del data
            rows[key] = row
        return dict(version=pkg.version, url=pkg.url, bytes=pkg.size, board='j716cap',
                    entries=len(z.NameToInfo), members=rows,
                    selected_compressed_bytes=len(pkg.tail) + sum(z.getinfo(k).compress_size
                        for k in (*METADATA, *(targets[k][0] for k in SAVE))))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--fetch', action='store_true', help='get missing selected entries only')
    args = parser.parse_args()
    print(json.dumps({b: catalog(b, args.fetch) for b in BUILDS}, indent=2, sort_keys=True))
