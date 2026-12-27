"""Stage *only* in RAM, check every module, and keep a read-only offline result, without the key."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
import tree
from tree import HERE,STOCK,REL,BOARD,ROOT,ORIGIN,check,save,sha
import build
import signatures
import boardproof

LAB=HERE/'qualified'
NAMES=('vmlinuz','config','dtb-abi','pkgbase')


def inventory(base):
    table={}
    for node in base.rglob('*'):
        check(node.resolve()==node and not node.is_symlink(),'unexpected link')
        if node.is_dir():continue
        st=node.lstat()
        check(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_uid==os.getuid(),'unexpected file')
        rel=str(node.relative_to(base))
        check(rel in NAMES or ('/' not in rel and rel.startswith('modules.')) or
              (rel.startswith('kernel/') and rel.endswith('.ko')) or
              (node.parent==base/'dtbs' and rel.endswith('.dtb')),'unexpected output '+rel)
        table[rel]=sha(node)
    return table


def audit_modules(tree_root,manifest,image,certificate):
    check(image[56:60]==b'ARM\x64' and 512<len(certificate)<32768 and certificate in image,
          'wrong kernel or certificate')
    check(signatures.config(image)==(tree_root/'config').read_bytes(),'embedded configuration')
    build.validate(tree_root/'config')
    expected={k for k in manifest if k.endswith('.ko')}
    check(len(expected)>1800,'short module tree')
    found=set()
    for line in (tree_root/'modules.dep').read_text().splitlines():
        key,rest=line.split(':',1)
        check(key in expected and key not in found and all(x in expected for x in rest.split()),
              'kernel dependency index')
        found.add(key)
    check(expected==found,'missing dependency entries')
    old={str(p.relative_to(ORIGIN)).removesuffix('.zst').removesuffix('.xz')
         for p in (ORIGIN/'kernel').rglob('*.ko*') if p.is_file()}
    check(old==expected,'in-tree set differs from 79 '+str(sorted(expected^old)[:8]))
    # Use only the public certificate taken from this kernel. No signing
    # material is ever read by this audit. Exclude the optional APFS add-on.
    with signatures.pem(certificate,tree.RAM) as cert:
        for i,key in enumerate(sorted(found),1):
            data=(tree_root/key).read_bytes()
            check(hashlib.sha256(data).hexdigest()==manifest[key],'changed module')
            raw=signatures.verify_bytes(data,cert)
            check(raw[:6]==b'\x7fELF\x02\x01' and raw[16:20]==b'\x01\x00\xb7\x00'
                  and b'\0vermagic='+REL.encode()+b' ' in raw,'wrong architecture or vermagic '+key)
            if not i%500:print('Verified',i,flush=True)
    return len(found)


def stage(root,e,jobs):
    build.ready(root)
    out=root/'out'
    dest=root/'stage'
    img=out/'arch/arm64/boot/Image'
    trees=out/'arch/arm64/boot/dts/apple'
    check(img.stat().st_size>8*1024**2 and (out/'vmlinux').is_file() and (out/'Module.symvers').is_file(),
          'incomplete build')
    boardproof.qualify((tree.ORIGIN/'dtbs'/BOARD).read_bytes(),(trees/BOARD).read_bytes())
    check(sha(out/'.config')==boardproof.CONFIG,'configuration changed after preparation')
    check(json.loads((root/'objects.json').read_bytes())==
          json.loads((boardproof.PREPARED/'objects.json').read_bytes()),'unrecognized object build')
    for name,value in json.loads((root/'objects.json').read_bytes()).items():
        check(sha(out/name)==value,'different object after full build '+name)
    check(not os.path.lexists(LAB),'preserve prior qualification')
    dest.mkdir(mode=0o700,exist_ok=True)
    # An interruption never authorizes deletion. Keep each attempt in its own folder.
    attempt=Path(tempfile.mkdtemp(dir=dest,prefix='attempt-'))
    usr=attempt/'usr'
    usr.mkdir()
    build.make(root,e,'modules',['INSTALL_MOD_PATH='+str(usr),'INSTALL_MOD_STRIP=1',
             'DEPMOD=/usr/bin/true','modules_install'],jobs,timeout=600)
    modules=usr/'lib/modules'/REL
    check(modules.resolve()==modules and modules.is_dir(),'missing stage')
    for name in ('build','source'):
        link=modules/name
        if link.is_symlink():link.unlink()
    save(modules/'config',(out/'.config').read_bytes())
    save(modules/'vmlinuz',img.read_bytes())
    save(modules/'pkgbase',b'linux-aurora\n')
    save(modules/'dtb-abi',b'1\n')
    (modules/'dtbs').mkdir()
    for dt in sorted(trees.glob('*.dtb')):save(modules/'dtbs'/dt.name,dt.read_bytes())
    build.job(root,e,'depmod',['/usr/bin/depmod','-b',usr,'-a',REL])
    table=inventory(modules)
    check(table['dtbs/'+BOARD]==boardproof.SIGNAL,'unexpected DTB')
    cert=(out/'certs/signing_key.x509').read_bytes()
    count=audit_modules(modules,table,img.read_bytes(),cert)
    meta=dict(kind='local-build',variant='full',signed_by_upstream=False,
              base_release=STOCK,base_package_sha256=tree.PACKAGE,
              source='https://github.com/aurora-silicon/linux',source_commit=tree.BASE,
              source_sha256=tree.ARCHIVE,patches=[dict(file=tree.PATCH.name,sha256=tree.PATCH_SHA)],
              builder='J716c native, clang 23.1.7, rustc 1.100.1, upstream patched bindgen 0.73.2',
              config_sha256=table['config'],base_config_sha256=tree.CONFIG,
              bindgen_sha256=build.GENERATOR,modules=count,image_sha256=table['vmlinuz'],
              dtb_sha256=table['dtbs/'+BOARD])
    audit=dict(status='offline only, hardware unqualified',release=REL,excluded=['extra/apfs.ko'],
               verified=count,files=table,certificate_sha256=hashlib.sha256(cert).hexdigest(),
               source_inputs=tree.INPUTS_SHA,host_tests=json.loads((root/'host.json').read_bytes()),
               verdicts=dict(on_device_boot=False,idle_power_measured=False),
               code={f.name:sha(f) for f in sorted(HERE.glob('*.py'))})
    with tempfile.TemporaryDirectory(dir=HERE,prefix='.holding-') as tmp:
        final=Path(tmp)/'candidate'
        target=final/'usr/lib/modules'/REL
        final.mkdir()
        # Copy only verified files under the module directory. No kernel build or key tree.
        for name,value in table.items():
            path=modules/name
            check(path.resolve()==path and sha(path)==value,'changed staging input')
            save(target/name,path.read_bytes())
        check(inventory(target)==table,'copy verification')
        for name,value in [('local.json',meta),('audit.json',audit)]:
            save(final/name,(json.dumps(value,indent=2)+'\n').encode())
        save(final/'public.x509',cert)
        check(not os.path.lexists(LAB),'concurrent qualification')
        final.rename(LAB)
    print('Offline qualification',LAB,count,table['vmlinuz'],flush=True)
