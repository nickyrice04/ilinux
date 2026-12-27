"""Replay the pinned text tasks under the AC controller, with recovery between jobs.

The original prompt generator, codec, state reset, stop rule, quality scorer, timing
boundaries and energy integrator come from the Mac checkout. No downloaded Python.
"""
from pathlib import Path
import hashlib,json,os,re,sys,time
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parents[1]/'qwen')]
from verified import MODEL,ROOT,Q,LAB,REV,check,require
from service import resources
sys.path[:0]=[str(Q),str(Q.parent),str(Q.parent/'quality')]
from run import decode,check_boundary,Codec
from engine import digest,version,prompts
from energy import sustained
import quality
from network import Decoder,mx
from preflight import ordered_experts
from fastpath import delta,prefill_checkpoint
import bundle

MAC=ROOT/'benchmarks/results/macos-2026-12-11-eyelinux/qwen4'
native_digest='cd3f1430cf2d39bbacceb0a542388b47e5cdb6f89666ccf652967a30da52e236'
question='What is 17 + 25? Reply only with the number.'
def emit(**row):print(json.dumps(row,allow_nan=False),flush=True)
def read_mac(file):
    rows=list(map(json.loads,(MAC/(file+'.jsonl')).read_bytes().splitlines()))
    require(rows[0]['revision']==REV and rows[0]['backend']=='metal','Mac data mismatched')
    return rows[1:]
def cool(mode,seconds=4):
    t=time.monotonic()
    while True:
        temp=resources(mode)
        elapsed=time.monotonic()-t
        if temp<62 and elapsed>=seconds:return round(temp,2)
        require(elapsed<155,'cooldown deadline')
        time.sleep(.5)

class Alternate(Decoder):
    sorted_op=None
    tile=0
    pending=None
    order_sha=None
    min_prefill=32
    captured=False
    tape_sha=None
    def forward(self,batch):
        if self.captured and self.history and len(batch[0])==1:
            return self.replay_one(batch)
        return super().forward(batch)
    threshold=None
    special=None
    path_q8=None
    extension_sha=None
    def project(self,path,x,experts=None):
        if self.special and experts is not None:
            if self.tile and x.shape[0]*x.shape[1]>=self.min_prefill:
                return self.ordered.expert(self,path,x,experts)
            return self.q8.expert(self,path,x,experts)
        return super().project(path,x,experts)
    use_delta=False
    joined=False
    blended=False
    bundled=False
    prefill_every=0
    segments=1
    def read_streams(self,p,x,last=False):
        if not last:
            if self.segments>=2 and p.endswith('mlp_hyper_connection.'):
                mx.async_eval(x)
            if self.prefill_every and x.shape[1]>1 and p.endswith('attn_hyper_connection.'):
                i=int(p.split('.')[3])
                prefill_checkpoint(i,x,self.prefill_every)
        if self.bundled and x.shape[:2]==(1,1) and not last:
            item=bundle.streams(self,p,x)
        else:item=super().read_streams(p,x,last)
        if not last and self.segments==4:mx.async_eval(*item)
        return item
    def attend(self,p,x,start):
        if self.bundled and start and x.shape[:2]==(1,1):
            return bundle.attention(self,p,x,start)
        return super().attend(p,x,start)
    def gdn(self,p,x):
        if self.use_delta and x.shape[1]==1 and p in self.cache:
            if self.bundled and x.shape[0]==1:return bundle.recurrent(self,p,x)
            return delta(self,p,x)
        return super().gdn(p,x)
    def experts(self,p,x):
        if self.blended and x.shape[:2]==(1,1):return bundle.blended(self,p,x)
        if self.joined:
            from join import merged
            return merged(self,p,x)
        if self.threshold is not None and x.shape[0]*x.shape[1]>=self.threshold:
            return ordered_experts(self,p,x)
        return super().experts(p,x)
def create(mode,variant,task):
    # b = reference, n = native gather, w = padded 8-row gates, g = grouped 64+
    # All variants use 8-bit affine weights and the original 2,048-position budget.
    m=re.fullmatch(r'([bngdjfmlzkcvxyutaoi])(w?)(0|1|2|4|8|16)(?:p(0|1|2|4|8|16)([hq]?))?',variant)
    require(m,'invalid test variant')
    kind,wide,step,prefill,split=m.groups()
    options={'submit_every':int(step),'pad_decode':bool(wide)}
    if kind in ('n','g','f','m','l'):
        import sysconfig
        folder=LAB/'eye-native'
        lib=folder/('eye_gather'+sysconfig.get_config_var('EXT_SUFFIX'))
        require(not lib.is_symlink() and hashlib.sha256(lib.read_bytes()).hexdigest()==native_digest,
                'unexpected gather extension')
        options.update(mode='random',native=folder,prefill_readers=8)
    mx.set_default_device(mx.gpu if mode=='gpu' else mx.cpu)
    mx.set_cache_limit(768<<20)
    t=time.perf_counter()
    codec=Codec(MODEL)
    net=Alternate(MODEL,**options)
    net.prefill_every=int(prefill or 0)
    net.segments={'h':2,'q':4}.get(split,1)
    if kind in ('g','l'):net.threshold=64
    net.use_delta=kind in ('d','j','f','m','l','z','k','c')
    net.blended=kind=='c'
    if kind in 'vxyutaoi':
        require(mode=='gpu','Vulkan needed')
        sys.path.insert(0,str(HERE.parent))
        from q8 import adapt
        net.q8=adapt
        net.special,net.path_q8,net.extension_sha=adapt.get('x' if kind in 'aoi' else kind)
        net.blended=net.use_delta=True
        if kind in 'oi':
            from order import adapt as sorter
            net.sorted_op,net.order_sha=sorter.load()
            net.ordered=sorter
            net.tile=int(os.environ.get('EYE_TILE','1'))
            net.min_prefill=int(os.environ.get('EYE_THRESHOLD','32'))
            require(net.tile in (1,2,4) and net.min_prefill>=32,'invalid threshold')
        if kind in 'ai':
            import trace_layers
            net.tape_sha=trace_layers.enable()
            net.replay_one,net.traces=trace_layers.bind(net)
            net.captured=True
    if kind in ('j','m','k'):
        require(mode=='gpu','GPU packing only')
        from join import join
        started=time.perf_counter()
        original=mx.get_active_memory()
        for i in range(40):
            resources(mode)
            for prefix in ('shared_expert.','switch_mlp.'):
                join(net,f'language_model.model.layers.{i}.mlp.'+prefix,remove=True)
            require(mx.get_active_memory()<original+(2<<30),'retained too much after pack')
        net.joined=True
        pack_s=round(time.perf_counter()-started,4)
    else:pack_s=0
    if kind in ('z','k') or task in ('stack','logits'):
        require(mode=='gpu' and net.use_delta and not wide,'need narrow delta path')
        started=time.perf_counter()
        old=mx.get_active_memory()
        bundle.prepare(net)
        require(mx.get_active_memory()<old+(2<<30),'large compacted projections')
        pack_s+=round(time.perf_counter()-started,4)
        net.bundled=kind in ('z','k')
    if mode=='cpu':
        require(task in ('smoke','short') and not wide and kind in ('b','n'),'CPU reference only')
        import cpu
        cpu.prepare(net)
    emit(bench='qwen4-linux',revision=REV,device=mode,version=version('mlx-omarchy') or version('mlx'),
         mlx_lm=version('mlx-lm'),variant=variant,task=task,submit_every=net.submit_every,
         fused_delta=net.use_delta,joined=net.joined,blended=net.blended,bundled=net.bundled,pack_s=pack_s,
         q8_scheme=net.path_q8,extension_sha=net.extension_sha,tape_sha=net.tape_sha,
         fusion=os.getenv('EYE_FUSION'),wave=os.getenv('MLX_OMARCHY_WAVE_SCHED'),order_sha=net.order_sha,tile=net.tile,threshold=net.min_prefill,
         prefill_every=net.prefill_every,segments=net.segments,work=os.getenv('MLX_OMARCHY_BATCH_WORK'),
         pad_decode=net.pad_decode,native_gather='native' in options,group_threshold=net.threshold,
         coop16=os.environ.get('MLX_OMARCHY_GATHER_QMM_COOPMAT16')=='1',
         load_s=round(time.perf_counter()-t,3),memory_MiB=mx.get_active_memory()>>20)
    return net,codec

def answers(model,codec,mode,quick):
    ref=read_mac('widequality')[-1]
    task=hashlib.sha256(Path(quality.__file__).read_bytes()).hexdigest()
    require(task==ref['task_source'],'quality set changed')
    cases={}
    for name,(text,target) in quality.CASES.items():
        if quick and name!='code/slice':continue
        start=cool(mode,3)
        ids=codec.chat(text)
        key=digest(ids)
        require(key==ref['rows'][name]['input_sha256'],'quality input changed')
        out,stats=decode(model,[ids],quality.LIMIT,stop=True,codec=codec)
        response=codec.decode(out[0])
        flag=quality.score(name,response)
        row={'pass':flag,'tokens':len(out[0]),'input_sha256':key,'output_sha256':digest(response)}
        cases[name]=row
        emit(case=name,start_C=start,stop=stats['stopped'],passed=flag,
             match_text=row['output_sha256']==ref['rows'][name]['output_sha256'],
             seconds=stats['end_to_end_s'],first_token_ms=stats['first_token_ms'])
        if quick:require(stats['stopped'] and flag,'smoke response disagrees')
    if not quick:
        require(set(cases)==set(ref['rows']),'unmatched cases')
        emit(bench='qwen4-quality',task_source=task,scores=quality.totals(cases),rows=cases,
             matched=sum(x['output_sha256']==ref['rows'][n]['output_sha256'] for n,x in cases.items()))
def text(model,codec,mode,reps):
    expected=None
    ids=codec.chat(question)
    mac=read_mac('widetext')[0]
    require(digest([ids])==mac['input_sha256'],'first answer input changed')
    for r in range(reps):
        for cached in ((False,True) if r%2==0 else (True,False)):
            start=cool(mode,3)
            out,data=decode(model,[ids],16,prefix=len(ids)-1 if cached else 0,stop=True,codec=codec,split=True,target='42')
            if expected is None:expected=out
            require(out==expected,'stopped output changed')
            emit(protocol='split-text',rep=r,start_C=start,match_mac=mac['output_sha256']==data['output_sha256'],**data)
def grid(model,mode,shapes,reps,count=64):
    # Exact shape and alternating cache order in run.py, with rests outside timing.
    mac=read_mac('wide')+read_mac('widelong')
    expect={}
    for rep in range(reps):
        for b,n in shapes:
            rows=prompts(n,b,248320)
            src=next(x for x in mac if (x['batch'],x['prompt_tokens'])==(b,n))
            key=digest(rows)
            require(src['input_sha256']==key,'benchmark prompt changed')
            for cache in ((False,True) if rep%2==0 else (True,False)):
                start=cool(mode,6)
                out,data=decode(model,rows,count,prefix=n-1 if cache else 0,split=True)
                require(all(len(o)==count for o in out) and out==expect.setdefault(key,out),
                        'inconsistent split-last answers')
                matches=src['output_sha256']==data['output_sha256'] if count==src['tokens_per_lane'] else None
                emit(protocol='split-last',rep=rep,start_C=start,end_C=resources(mode),
                     match_mac=matches,matches_first=True,**data)
def tune(net,mode,task):
    extension=net.special
    # Cold preparation excluded. Compare a fixed boundary and identical weights.
    rows=prompts(128,1,248320)
    if task=='submit':
        sequence=(4,0,8,1,16,2,2,16,1,8,0,4)
    elif task=='fill':
        sequence=(0,2,1,4,8,8,4,1,2,0)
    elif task=='divide':
        sequence=(1,2,4,4,2,1,2,4,1)
    elif task in ('delta','stack','blend','projection'):
        sequence=(False,True,True,False,True,False,False,True)
    elif task=='gates':
        if not net.pad_decode:net._prepare_gates()
        sequence=(False,True,True,False,True,False,False,True)
    else:raise ValueError('unknown schedule')
    ref=None
    for i,val in enumerate(sequence):
        if task=='submit':net.submit_every=val
        elif task=='fill':net.prefill_every=val
        elif task=='divide':net.segments=val
        elif task=="delta":net.use_delta=val
        elif task=='projection':
            require(extension is not None,'missing custom kernel')
            net.special=extension if val else None
        elif task=='blend':net.blended=val
        elif task=='stack':net.bundled=val
        else:net.pad_decode=val
        start=cool(mode,5)
        out,data=decode(net,rows,18,split=True)
        if ref is None:ref=out
        emit(protocol=task,order=i,setting=val,start_C=start,match=out==ref,**data)
        require(out==ref,'answer changed with submission or gate shape')

def logits(net,mode,projection=False):
    import numpy as np
    seq=prompts(128,1,248320)
    check=[]
    extension=net.special
    if projection:require(extension is not None,'missing custom kernel')
    for packed in (False,True):
        cool(mode,5)
        net.reset()
        if projection:net.special=extension if packed else None
        else:net.bundled=packed
        # Feed the same eight tokens, regardless of logits or top-1 agreement.
        mx.eval(net.forward([seq[0][:-8]]))
        for i,token in enumerate(seq[0][-8:]):
            current=np.asarray(net.forward([[token]]).astype(mx.float32)).copy()
            require(current.shape==(1,248320) and np.isfinite(current).all(),'invalid logits')
            if not packed:check.append(current)
            else:
                ref=check[i]
                equal=np.array_equal(current,ref)
                emit(protocol='q8-logits' if projection else 'packed-logits',step=i,same_logits=equal,
                     rel=float(np.linalg.norm(current-ref)/np.linalg.norm(ref)),
                     top=bool(np.argmax(current)==np.argmax(ref)))
                if not projection:require(equal,'packing changed logits')
def order_test(net,mode,task):
    import numpy as np
    # A different reduction path can change logits. Preserve the exact reference
    # before deciding whether any candidate warrants a separate quality run.
    for b,n in ([(1,128)] if task=='route' else [(4,128),(1,512)]):
        rows=prompts(n,b,248320)
        references={}
        for i,route in enumerate('ABBA'):
            start=cool(mode,5)
            net.threshold=None if route=='A' else 64
            net.reset()
            t=time.perf_counter()
            scores=net.forward(rows)
            pick=mx.argmax(scores,axis=-1)
            mx.eval(pick,scores)
            ms=(time.perf_counter()-t)*1e3
            values=np.asarray(scores.astype(mx.float32)).copy()
            require(values.shape==(b,248320) and np.isfinite(values).all(),'invalid logits')
            ref=references.setdefault(route,values)
            require(np.array_equal(values,ref),'nonrepeatable logits')
            base=references['A']
            emit(protocol='ordered-experts',order=i,shape=[b,n],route=route,first_ms=round(ms,2),
                 start_C=start,match_top=np.argmax(base,axis=1).tolist()==pick.tolist(),
                 relative=float(np.linalg.norm(values-base)/np.linalg.norm(base)),
                 max_delta=float(np.abs(values-base).max()),
                 same_logits=np.array_equal(values,base))
def power(net,mode,task):
    # Only a 30 second lower bound with 128 output tokens matches widepower.
    count=128 if task!='burst' else 32
    duration=30 if task in ('energy','paced') else 15
    rows=prompts(128,1,248320)
    ref=read_mac('widereverse')[-1]
    require(digest(rows)==ref['input_sha256'] and ref['tokens_per_lane']==128,'power protocol changed')
    cool(mode,8)
    # Give a sustained train an idle start. This rest ends before warmup.
    since=time.monotonic()
    while task in ('power','energy','paced') and resources(mode)>=55:
        require(time.monotonic()-since<145,'insufficient thermal headroom for long run')
        time.sleep(1)
    expected=[]
    pauses=[]
    def step():
        if task=='paced':
            from service import pace
            delay=pace(mode)
            if delay:pauses.append(round(delay,3))
        elif resources(mode)>=77:
            from service import recover
            started=time.monotonic()
            recover(mode)
            pauses.append(round(time.monotonic()-started,3))
        d=decode(net,rows,count)[1]
        if not expected:expected.append(d['output_sha256'])
        require(d['output_sha256']==expected[0],'different output')
        return d
    result=sustained(step,duration,None)
    emit(protocol='whole-energy',prompt_tokens=128,tokens_per_lane=count,output_sha256=expected[0],pauses=pauses,
         input_sha256=digest(rows),match_mac=expected[0]==ref['output_sha256'] if count==128 else None,**result)
def main(mode,folder,task,variant):
    require(Path(folder)==MODEL and mode in ('cpu','gpu'),'expected exact model and mode')
    check()
    net,codec=create(mode,variant,task)
    try:
        if task in ('short','smoke'):
            first=None
            ids=codec.chat(question)
            for r in range(2):
                cool(mode,3)
                out,data=decode(net,[ids],16,stop=True,codec=codec,target='42')
                if first is None:first=out
                require(first==out,'known answer changed')
                emit(protocol='whole-text',rep=r,**data)
            if task=='smoke':answers(net,codec,mode,True)
        elif task=='quality':answers(net,codec,mode,False)
        elif task=='resume':
            from idlegap import replay
            replay(net,codec,emit)
        else:
            decode(net,[codec.chat('Reply only with blue.')],3)
            if task=='trace':
                import trace_layers
                trace_layers.validate(net,mode,emit)
            elif task=='routing':
                from order.compare import validate
                validate(net,mode,emit)
            elif task=='text':text(net,codec,mode,5)
            elif task=='all':grid(net,mode,[(1,128),(4,128),(1,512)],3)
            elif task=='one':grid(net,mode,[(1,128)],3)
            elif task=='four':grid(net,mode,[(4,128)],3)
            elif task=='doc':grid(net,mode,[(1,512)],3)
            elif task=='long':grid(net,mode,[(1,1536)],3)
            elif task=='pilot':grid(net,mode,[(1,128)],1,12)
            elif task=='batch':grid(net,mode,[(4,128),(1,512)],1,8)
            elif task in ('submit','gates','delta','stack','blend','projection','fill','divide'):tune(net,mode,task)
            elif task=='logits':logits(net,mode)
            elif task=='project':logits(net,mode,True)
            elif task in ('route','packed'):order_test(net,mode,task)
            elif task in ('affinity','screen'):
                from stages import screen
                screen(net,mode,task,emit)
            elif task=='stages':
                from stages import run as probe
                probe(net,mode,emit)
            elif task=='expense':
                from expense import measure
                measure(net,mode,emit)
            elif task in ('burst','power','energy','paced'):power(net,mode,task)
            elif task=='boundary':
                rows=prompts(128,1,248320)
                cool(mode,6)
                emit(protocol='whole-vs-split',steps=64,input_sha256=digest(rows),**check_boundary(net,rows,64))
            else:raise ValueError('unknown plan')
        emit(done=True,peak_MiB=mx.get_peak_memory()>>20)
    finally:
        net.reset()
        net.lex.close()
if __name__=='__main__':main(*sys.argv[1:])
