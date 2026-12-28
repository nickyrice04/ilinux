#!/usr/bin/python3 -IB
"""Rust 1.101.0, the version Aurora built kernel 100 with. Same checks as summit/toolchain/rust.py: Rust's release key for the list and for
each file, plus the checksums from the list. Unpacked here only; the system's Rust stays as it is."""
from pathlib import Path
import os,re,subprocess as sp,sys,tempfile,tomllib
from concurrent.futures import ThreadPoolExecutor
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'toolchain'))
import rust as R
def main():
    os.umask(0o077); d=HERE/'dist'; d.mkdir(exist_ok=True); dest=HERE/'rust'
    R.need(not dest.exists(),'already there')
    base='https://static.rust-lang.org/dist/'; m=d/'channel-rust-1.101.0.toml'
    R.download(base+m.name+'.asc',d/(m.name+'.asc'),16384); R.download(base+m.name,m,4000000); R.signed(d/(m.name+'.asc'),m)
    book=tomllib.loads(m.read_text()); R.need(book['pkg']['rustc']['version'].startswith('1.101.0 (4fe83d837'),'another compiler: '+book['pkg']['rustc']['version'])
    def get(name):
        sel=book['pkg'][name]['target']['*' if name=='rust-src' else R.HOST]; url,want=sel['xz_url'],sel['xz_hash']
        R.need(re.fullmatch(r'https://static\.rust-lang\.org/dist/[0-9-]{10}/[a-z0-9._-]+',url) and re.fullmatch('[0-9a-f]{64}',want),'URL')
        f=d/url.split('/')[-1]; sig=f.with_suffix('.xz.asc'); R.download(url+'.asc',sig,16384); R.download(url,f,250000000,want); R.signed(sig,f)
        return f,(name if name!='rust-std' else name+'-'+R.HOST),want
    with ThreadPoolExecutor(5) as pool: got=list(pool.map(get,R.PACKAGES))
    with tempfile.TemporaryDirectory(dir=HERE) as work:
        for f,part,want in got:
            sp.run(['/usr/bin/bsdtar','--no-same-owner','--no-same-permissions','--strip-components','2','-xf',f,'-C',work,f.name.removesuffix('.tar.xz')+'/'+part+'/'],check=True); print('verified',f.name,want[:12])
        for t in ('cargo','rustc','rustfmt'): print(sp.check_output([Path(work)/'bin'/t,'--version'],text=True).strip())
        R.need((Path(work)/'lib/rustlib/src/rust/library/core/src/lib.rs').is_file(),'src'); os.rename(work,dest); os.mkdir(work)
main()
