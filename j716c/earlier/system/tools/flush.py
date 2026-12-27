"""Which archived Mac storage methods reach an explicit flush?

This describes control flow only, including the alternatives to a flush.
It cannot count commands issued by the machine or identify a runtime dispatch.
"""
import json,re,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from structure import require,relate

TERMS={'embedded_sync':'IOEmbeddedNVMeBlockDevice13doSynchronize',
       'ordinary_sync':'IONVMeBlockStorageDevice13doSynchronize',
       'embedded_io':'IOEmbeddedNVMeBlockDevice16doAsyncReadWrite',
       'ordinary_io':'IONVMeBlockStorageDevice16doAsyncReadWrite',
       'issue':'AppleEmbeddedNVMeController10IssueFlushEj',
       'command':'AppleNVMeRequest17BuildCommandFlushEjj',
       'store':'AppleNVMeRequest23BuildCommandWriteStruct'}
EDGES=[('ordinary_sync','command',1),('issue','command',1),('embedded_sync','command',0),
       ('embedded_sync','issue',0),('embedded_io','issue',1),('ordinary_io','issue',0),
       ('embedded_io','store',1),('ordinary_io','store',1)]

def signed(value,n):
    return ((value&((1<<n)-1))^(1<<(n-1)))-(1<<(n-1))

def controls(lines):
    all_next=[]
    for i,(op,_,w) in enumerate(lines):
        if w>>26==5:n=[i+signed(w,26)]
        elif w>>24==0x54 or (w>>25)&63==26:n=[i+1,i+signed(w>>5,19)]
        elif (w>>25)&63==27:n=[i+1,i+signed(w>>5,14)]
        elif (op in ('tail','return','br','braa','brab','ret','retaa','retab','brk') or
                i==len(lines)-1):n=[]
        else:n=[i+1]
        all_next.append([v for v in n if 0<=v<len(lines)])
    return all_next

def reaches(next_,begin,goal,removed=()):
    seen=set(removed)
    stack=[begin]
    while stack:
        i=stack.pop()
        if i in seen:continue
        if i==goal:return True
        seen.add(i)
        stack+=next_[i]
    return False

def embedded(seq):
    require(len(seq)==15,'unrecognized synchronization path')
    graph=controls(seq)
    require([k for k,v in enumerate(graph) if len(v)>1]==[3,5] and
            graph[3]==[4,13] and graph[5]==[6,13],'synchronization guard')
    require(seq[1][0]=='ldrb' and '[x0' in seq[1][1] and seq[2][0]=='cmp' and
            seq[2][1].endswith('#1') and seq[3][0]=='b.ne','device check')
    require(seq[4][0]=='ldr' and '[x0' in seq[4][1] and seq[5][0]=='cbz','pointer guard')
    require(seq[12][0]=='tail' and graph[12]==[] and seq[14][0]=='ret' and
            seq[13][0]=='mov' and re.search(r'w0, (wzr|#0$)',seq[13][1]),'return')
    require(all(reaches(graph,0,k) for k in (12,13)) and not reaches(graph,12,13),'alternatives')
    return dict(early_success=True,conditions=2,indirect_tail=True,indirect_callee_resolved=False)

def io(seq):
    graph=controls(seq)
    # Identify the unique direct call site in a previously matched, pinned image.
    require(len(graph)==662 and seq[543][0]=='bl' and seq[527][0]=='cbnz'
            and graph[527]==[528,556],'dispatch shape')
    require(reaches(graph,0,543) and not reaches(graph,0,543,[527])
            and reaches(graph,556,570) and not reaches(graph,556,543),'optional path')
    require(all(reaches(graph,0,543,[k]) for k in (354,363)) and not
            reaches(graph,0,543,[354,363]),'two suppliers')
    require(all(not reaches(graph,0,543,[i]) for i in (12,87)) and
            not reaches(graph,64,543),'common prefix')
    def reg(n):
        return re.findall(r'\b[xw]([0-9]+)\b',seq[n][1])
    def slot(n):
        m=re.search(r'\[sp, #(\d+)\]$',seq[n][1])
        require(m is not None,'stack')
        return int(m[1])
    require(seq[12][0]=='mov' and reg(12)[1]=='2' and seq[87][0]=='stp' and
            reg(12)[0]==reg(87)[1] and 19<=int(reg(12)[0])<=28,'argument')
    require(seq[354][0]==seq[363][0]=='ldr' and slot(87)+8==slot(354)==slot(363)
            and reg(354)==reg(363)==reg(527) and 19<=int(reg(527)[0])<=28
            and seq[527][1].startswith('cbnz x'),'guarded value')
    return dict(nonzero_skips_direct_site=True,call_has_bypass=True,
                argument_flow='consistent with block zero, conditional on stack and register provenance',
                indexed_by_public_signature=True,flush_rate_known=False)

def inspect(read,keys,info,check_call):
    check_call('embedded_io','issue',543)
    require(keys['embedded_io'].endswith('EP18IOMemoryDescriptoryyP19IOStorageAttributesP19IOStorageCompletion')
            and keys['embedded_sync'].endswith('Eyyj'),'storage signatures')
    return dict(embedded_sync=embedded(read('embedded_sync')),embedded_io=io(read('embedded_io')))
def verify():
    return relate('IONVMeFamily',TERMS,EDGES,inspect)
if __name__=='__main__':print(json.dumps(verify(),indent=2,sort_keys=True))
