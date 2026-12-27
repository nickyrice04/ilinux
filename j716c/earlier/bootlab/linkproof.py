"""Read-only consistency check across the local kernel build, package, rehearsal and virtual boots."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
KT = ROOT / 'kernel'
sys.path.insert(0, str(KT))
from ktrial import bundle, cli
sys.path.insert(0, str(ROOT/'bootlab'))
import receipts

PIN = '6f6c511a1c7bfc6acc6bfdd60ce59e460beabdc167423d51ef933da5c5b10988'
PREFIX = 'efi/aurora/eye58d/'
SIGNATURES = ROOT / 'dart/evidence/signatures-9eed10a29f2a.json'
GUEST = ROOT / 'bootlab/logs/eye58d-ddfokb3v/proof.json'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def need(cond, why):
    if not cond:
        raise ValueError(why)


def read(filename):
    return json.loads(filename.read_bytes())


def link(doc, sig, plan, rehearsal, guest, tool):
    prov = doc['provenance']
    files = doc['files']
    need(plan['bundle']['bundle_json_sha256'] == PIN and
         plan['bundle']['files_sha256'] == doc['files_sha256'], 'wrong bundle')
    need(plan['tool_sha256'] == tool, 'plan no longer matches ktrial')
    need(sig['signed_by_upstream'] is prov['signed_by_upstream'] is False and
         prov['kind'] == 'local-build' and prov['variant'] == 'full', 'incorrect origin')
    need(sig['release'] == plan['release'] == doc['release'] == '7.3.0-1-58-dart1-ARCH', 'release')
    need(prov['candidate_verdict'] == 'PASS' and prov['candidate_warnings'] == [], 'candidate gates')
    for key in ('config_sha256', 'image_sha256'):
        need(prov[key] == sig[key], key)
    prefix = f"root/usr/lib/modules/{doc['release']}/"
    modules = {k[len(prefix):]: v[0] for k, v in files.items() if k.startswith(prefix) and k.endswith('.ko')}
    need(sig['verified'] == len(modules) == prov['modules'] == 2005 and
         sig['module_sha256'] == modules, 'the package differs from the verified module set')
    need(sig['config_sha256'] == files[prefix+'config'][0] and
         sig['image_sha256'] == files[prefix+'vmlinuz'][0], 'module root image or config')
    need(prov['dtb_sha256'] == prov['board']['source_sha256'] == files[prefix+'dtbs/t6050-j716c.dtb'][0],
         'source DT')
    need(files[PREFIX+'t6050-j716c-j716s.dtb'][0] == prov['board']['output_sha256'] ==
         plan['base']['measurements']['esp-dtb'], 'the handoff tree differs from v10')
    need(plan['id'] == rehearsal['plan'] and rehearsal['world'] == 'real' and rehearsal['ok'] is True and
         rehearsal['policy'] == plan['policy'] == 'guarded' and rehearsal['efi_restored_exactly'] is True
         and rehearsal['root_restored_exactly_except_journal'] is True, 'rollback receipt')
    need(guest['complete'] is True and len(guest['trials']) == 3, 'guest trials incomplete')
    stage, recover, negative = guest['trials']
    for trial in (stage, negative):
        need(trial['key'] == 'eye58d' and trial['release'] == doc['release'] and
             trial['kernel_gz'] == files[PREFIX+'Image.gz'][0] and
             trial['initramfs'] == files[PREFIX+'initramfs.cpio.gz'][0], 'guest artifact')
    need(recover['key'] == 'v10' and recover['kernel_gz'] == plan['base']['measurements']['esp-kernel']
         and recover['initramfs'] == plan['base']['measurements']['esp-initramfs'], 'guest fallback')
    need(stage['rc'] == recover['rc'] == 0 and stage['witness'][-1] == 'WITNESS PASS stage'
         and recover['witness'][-1] == 'WITNESS PASS recover'
         and negative['witness'] == ['ilinux initramfs: the root partition did not mount.'], 'guest witnesses')


def main():
    base = KT / 'bundles/eye58d'
    need(digest((base/'bundle.json').read_bytes()) == PIN, 'unrecognized build')
    b = bundle.load(base)
    b.verify()
    sig = read(SIGNATURES)
    need(digest((ROOT/'dart/lab/root58/local.json').read_bytes()) == sig['manifest_sha256'], 'build manifest')
    need(digest(gzip.decompress(b.read(PREFIX+'Image.gz'))) == sig['image_sha256'], 'packaged kernel bytes')
    path, plan, _, rehearsal = receipts.find('eye58d','guarded')
    link(b.meta, sig, plan, rehearsal, read(GUEST), cli.tool_digest())
    print('Plan',path,plan['id'])
    print('PASS local 58-dart1, 2005 verified modules, v10 handoff, guarded rollback, virtual boots')
    print('This comparison does not test a live boot, the FAT volume or physical hardware.')


if __name__ == '__main__':
    main()
