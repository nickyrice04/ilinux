"""Reads Apple's board description for this Mac (in memory, nothing saved).  adt.py BUILD REGEX [PROPREGEX]"""
import sys,re,ctypes as C
from pathlib import Path
from struct import unpack_from
sys.dont_write_bytecode=True
sys.path.insert(0,'/home/omarchy/Projects/eyelinux/summit/mac-reference')
import coverage as cov
R=Path('/home/omarchy/eyelinux/build/astra-lab')
def tree(build):
    raw=(R/f'{build}-J716c/DeviceTree.j716cap.im4p').read_bytes()
    a,b=cov.payload(raw,b'dtre')
    if raw[a:a+4]!=b'bvx2':return raw[a:b]
    n=8<<20;out=C.create_string_buffer(n);d=C.CDLL('/usr/lib/liblzfse.so').lzfse_decode_buffer;d.restype=C.c_size_t
    d.argtypes=[C.c_void_p,C.c_size_t,C.c_char_p,C.c_size_t,C.c_void_p];m=d(out,n,raw[a:b],b-a,None);return out.raw[:m]
def walk(d,o=0,path=''):
    np,nc=unpack_from('<II',d,o);o+=8;P={}
    for _ in range(np):
        name=d[o:o+32].split(b'\0')[0].decode();size=unpack_from('<I',d,o+32)[0]&0x7fffffff;o+=36;P[name]=d[o:o+size];o+=(size+3)&~3
    me=path+'/'+P.get('name',b'').split(b'\0')[0].decode();yield me,P
    for _ in range(nc):
        for x in walk(d,o,me):
            if isinstance(x,int):o=x
            else:yield x
    yield o
def show(v):
    t=v.rstrip(b'\0')
    if t and all(32<=c<127 or c==0 for c in t) and len(t)>2:return repr(t.decode().replace('\0',' | '))
    if len(v)%4==0:return ' '.join(f'{x:#x}' for x in unpack_from(f'<{len(v)//4}I',v))[:900]
    return v.hex()[:300]
if __name__=='__main__':
    d=tree(sys.argv[1]);pr=re.compile(sys.argv[3] if len(sys.argv)>3 else '.')
    for x in walk(d):
        if isinstance(x,int):continue
        p,P=x
        if re.search(sys.argv[2],p):
            print('##',p)
            for k,v in P.items():
                if pr.search(k):print('  ',k,f'[{len(v)}]',show(v))
