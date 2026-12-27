"""List every property of a compiled device tree as text: python3 -I lib/dts.py FILE [PATH-SUBSTRING]"""
import struct, sys
def nodes(d):
    magic,total,off,strs=struct.unpack('>4I',d[:16]); assert magic==0xd00dfeed
    p=off; stack=[]; out={}
    while True:
        t,=struct.unpack('>I',d[p:p+4]); p+=4
        if t==1:
            e=d.index(b'\0',p); stack.append(d[p:e].decode()); p=(e+4)&~3; out['/'.join(stack) or '/']={}
        elif t==2: stack.pop()
        elif t==3:
            n,o=struct.unpack('>2I',d[p:p+8]); p+=8; e=d.index(b'\0',strs+o); out['/'.join(stack) or '/'][d[strs+o:e].decode()]=d[p:p+n]; p=(p+n+3)&~3
        elif t==9: return out
def show(v):
    if v and v[-1]==0 and all(32<=c<127 or c==0 for c in v) and v[0]!=0 and b'\0\0' not in v: return '"'+'", "'.join(v[:-1].decode().split('\0'))+'"'
    return '<'+' '.join('%x'%x for x in struct.unpack('>%dI'%(len(v)//4),v))+'>' if len(v)%4==0 else v.hex()
if __name__=='__main__':
    for k,ps in nodes(open(sys.argv[1],'rb').read()).items():
        if len(sys.argv)<3 or sys.argv[2] in k: print(k); [print('   ',a,'=',show(b)[:300]) for a,b in ps.items()]
