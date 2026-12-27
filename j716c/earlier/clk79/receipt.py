#!/usr/bin/python3 -IB
"""Read-only consistency check of the offline 79-clk1 qualification, before any rehearsal."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import stat
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import tree,build,boardproof,evidence
from tree import ROOT,REL,STOCK,BOARD,check,sha
from evidence import LAB
import signatures

MODULE_BASE=LAB/'usr/lib/modules'/REL
NUMBER=2009
TOOLS=('tree.py','series.py','sources.py','boardproof.py','build.py','evidence.py')
CERT_CHECK='3d7bb7b73c5707a18337bc4673d5b154fca0402ce1d3280508fd1cb98448126f'


def regular(path,limit=2**21):
    st=path.lstat()
    check(path.resolve()==path and stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and
          0<st.st_size<=limit and not (st.st_mode&0o022),'unexpected file '+path.name)
    return path.read_bytes()


def pinned(x,expected):
    for key,value in expected.items():
        check(type(x.get(key)) is type(value) and x[key]==value,'wrong '+key)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def metadata(local,audit,table,pub):
    pinned(audit,dict(status='offline only, hardware unqualified',release=REL,verified=NUMBER,
                      certificate_sha256=digest(pub),files=table,source_inputs=tree.INPUTS_SHA,
                      excluded=['extra/apfs.ko'],verdicts=dict(on_device_boot=False,idle_power_measured=False)))
    pinned(local,dict(kind='local-build',variant='full',signed_by_upstream=False,
                      base_release=STOCK,base_package_sha256=tree.PACKAGE,
                      source='https://github.com/aurora-silicon/linux',source_commit=tree.BASE,
                      source_sha256=tree.ARCHIVE,bindgen_sha256=build.GENERATOR,modules=NUMBER,
                      patches=[dict(file=tree.PATCH.name,sha256=tree.PATCH_SHA)],
                      config_sha256=boardproof.CONFIG,base_config_sha256=tree.CONFIG,
                      image_sha256=table['vmlinuz'],dtb_sha256=boardproof.SIGNAL))
    check(table['dtbs/'+BOARD]==boardproof.SIGNAL and table['config']==boardproof.CONFIG and
          len([p for p in table if p.startswith('kernel/') and p.endswith('.ko')])==NUMBER,
          'module set, board or config')
    check(all(not x.startswith('extra/') for x in table),'unexpected extension')
    check(type(local['builder']) is str and local['builder'].startswith('J716c native, clang '),
          'missing local toolchain identity')


def host(audit):
    check(sha(Path(signatures.__file__))==CERT_CHECK,'certificate verifier changed')
    for f in TOOLS:
        check(sha(HERE/f)==audit['code'][f],'build script changed '+f)
    records=audit['host_tests']
    check(tuple(t['file'] for t in records)==build.HOST_TESTS and
          json.loads(regular(boardproof.PREPARED/'host.json'))==records,'host test coverage')
    for row in records:
        log=ROOT/row['evidence']
        check(log.parent==ROOT/'toolchain/logs' and log.resolve()==log and
              digest(regular(log/'build.log'))==row['log'] and
              json.loads(regular(log/'result.json'))['rc']==0,'host test '+row['file'])


def expected_modules():
    stored=json.loads(regular(ROOT/'kernel/bundles/eye79/bundle.json'))
    prefix=f'root/usr/lib/modules/{STOCK}/'
    expected={k[len(prefix):] for k in stored['files'] if k.startswith(prefix+'kernel/') and k.endswith('.ko')}
    check(stored['release']==STOCK and stored['provenance']['package_sha256']==tree.PACKAGE and
          len(expected)==NUMBER,'signed package inventory')
    return expected


def inspect(reverify=False):
    check(os.getuid()==os.geteuid()==1000 and HERE==Path.home()/'Projects/eyelinux/summit/clk79',
          'desktop account and reviewed path required')
    tree.inputs()
    tree.records()
    local=json.loads(regular(LAB/'local.json'))
    raw=regular(LAB/'audit.json')
    audit=json.loads(raw)
    host(audit)
    pub=regular(LAB/'public.x509',32768)
    table=evidence.inventory(MODULE_BASE)
    metadata(local,audit,table,pub)
    check({k for k in table if k.endswith('.ko')}==expected_modules(),'in-tree coverage')
    image=regular(MODULE_BASE/'vmlinuz',128<<20)
    config=regular(MODULE_BASE/'config')
    check(512<len(pub)<32768 and pub in image and image[56:60]==b'ARM\x64' and
          (b'Linux version '+REL.encode()+b' ') in image and digest(image)==local['image_sha256'] and
          signatures.config(image)==config and config==regular(boardproof.PREPARED/'config'),
          'kernel identity')
    check(regular(MODULE_BASE/'dtb-abi')==b'1\n','device tree ABI')
    build.validate(MODULE_BASE/'config')
    boardproof.qualify((tree.ORIGIN/'dtbs'/BOARD).read_bytes(),regular(MODULE_BASE/'dtbs'/BOARD))
    if reverify:
        # The original staging audit already checked every CMS signature.
        # Repeat it only when requested. No private certificate material is needed.
        check(evidence.audit_modules(MODULE_BASE,table,image,pub)==NUMBER,'signature coverage')
    return dict(release=REL,modules=NUMBER,board=boardproof.SIGNAL,config=boardproof.CONFIG,
                qualified_manifest=digest(raw),image=local['image_sha256'],
                local_sha256=sha(LAB/'local.json'),public_sha256=digest(pub)),table


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repeat-signatures',action='store_true')
    args=p.parse_args()
    os.umask(0o077)
    ids,_=inspect(args.repeat_signatures)
    print(json.dumps({**ids,'repeated_signatures':args.repeat_signatures,
                      'upstream_signed':False,'hardware_tested':False},indent=2))


if __name__=='__main__':main()
