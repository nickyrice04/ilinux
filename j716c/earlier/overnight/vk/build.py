"""Rebuild only the b10280 Vulkan translation unit. Do not touch the working library."""
import os, sys, json, shlex, difflib, hashlib, subprocess as sp
from pathlib import Path
HERE=Path(__file__).resolve().parent
LOCAL=Path.home()/'eyelinux/build/local-llama-v10'
OUT=Path.home()/'eyelinux/build/night/vk'
BUILD=LOCAL/'out'
SRC=LOCAL/'llama.cpp/ggml/src/ggml-vulkan/ggml-vulkan.cpp'
ORIGINAL=BUILD/'bin/libggml-vulkan.so.0.18.1'
HEADER=LOCAL/'Vulkan-Headers-vulkan-sdk-1.4.363.0/include'
SPIRV=LOCAL/'SPIRV-Headers/include'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def unique(s,a,b):
    if s.count(a)!=1:raise ValueError('review b10280 source around '+a[:72])
    return s.replace(a,b)
def tracing(s):
    s='#include "trace.hpp"\n'+s
    def after(anchor,body):
        nonlocal s
        s=unique(s,anchor,anchor+'\n    '+body)
    def before(anchor,body):
        nonlocal s
        s=unique(s,anchor,body+'\n    '+anchor)
    after('static void ggml_vk_wait_for_fence(ggml_backend_vk_context * ctx) {','++lab.waits; const auto lab_t0=lab_clock();')
    after('if (ctx->almost_ready_fence_pending) {','++lab.with_early;')
    before('// Spin (w/pause) waiting for the graph to finish executing.',
           'const auto lab_t1=lab_clock(); lab.sleep_ns+=lab_t1-lab_t0; unsigned long long lab_n=0;')
    after('while ((result = ctx->device->device.getFenceStatus(ctx->fence)) != vk::Result::eSuccess) {','++lab_n;')
    before('ctx->device->device.resetFences({ ctx->fence });\n}\n\nstatic constexpr uint32_t kSpvOp','lab.poll_ns+=lab_clock()-lab_t1; lab.polls+=lab_n;')
    after('static void ggml_vk_synchronize(ggml_backend_vk_context * ctx) {','++lab.sync;')
    before('ctx->device->compute_queue->handle->submit({ si }, ctx->fence);','++lab.transfer;')
    before('ctx->device->compute_queue->handle->submit({}, ctx->fence);','++lab.empty_fences;')
    before('ctx->p->q->handle->submit({}, fence);','++lab.empty_fences;')
    before('ctx->p->q->handle->submit(submit_infos, fence);','++lab.submits; lab.commands+=submit_infos.size(); if (fence) ++lab.attached;')
    after('static void ggml_vk_submit(vk_context& ctx, vk::Fence fence) {','lab_span ssubmit{lab.submit_ns};')
    before('subctx->s->buffer->buf.dispatch(wg0, wg1, wg2);','++lab.dispatch;')
    after('static ggml_status ggml_backend_vk_graph_compute(ggml_backend_t backend, ggml_cgraph * cgraph) {',
          '++lab.graphs; lab.nodes+=cgraph->n_nodes; lab_span sgraph{lab.graph_ns};')
    a='bool enqueued = ggml_vk_build_graph(ctx, cgraph, i,'
    before(a,'const auto rec=lab_clock();')
    after('last_node, almost_ready, submit);','lab.record_ns+=lab_clock()-rec; if (enqueued && submit) ++lab.cmd_batches;')
    before('ggml_vk_submit(compute_ctx, {});\n        ctx->submit_pending = true;',
           'if (!compute_ctx->seqs.empty()) ++lab.nonempty;')
    return s

def blocking(src):
    a=src.index('    // Spin (w/pause) waiting for the graph')
    b=src.index('    ctx->device->device.resetFences({ ctx->fence });',a)
    assert a<b and src[a:b].count('getFenceStatus')==1
    return src[:a]+'''    // Preserve the final completion boundary without a host spin loop.
    VK_CHECK(ctx->device->device.waitForFences({ ctx->fence }, true, UINT64_MAX), "completion fence");
'''+src[b:]

def prepare(kind):
    original=SRC.read_text()
    text={'original':lambda x:x,'trace':tracing,'sleep':blocking}[kind](original)
    out=OUT/kind
    out.mkdir(mode=0o700,parents=True,exist_ok=True)
    source=out/SRC.name
    source.write_text(text)
    if kind!='original':
        (HERE/(kind+'.patch')).write_text(''.join(difflib.unified_diff(original.splitlines(True),text.splitlines(True),
                                                               'a/ggml-vulkan.cpp','b/ggml-vulkan.cpp')))
    row,=[r for r in json.loads((BUILD/'compile_commands.json').read_text()) if Path(r['file'])==SRC]
    cwd=Path(row['directory'])
    assert cwd==BUILD/'ggml/src/ggml-vulkan'
    cli=shlex.split(row['command'])
    obj='CMakeFiles/ggml-vulkan.dir/ggml-vulkan.cpp.o'
    assert cli[0]=='/usr/bin/c++' and cli[-4:]==['-o',obj,'-c',str(SRC)]
    cmd=cli[:-4]+['-I',str(HERE),'-I',str(SRC.parent),'-isystem',str(HEADER),'-isystem',str(SPIRV),'-o',str(out/'vk.o'),'-c',str(source)]
    link=shlex.split((cwd/'CMakeFiles/ggml-vulkan.dir/link.txt').read_text())
    assert link[0]=='/usr/bin/c++' and link.count(obj)==1 and link.count('-o')==1
    assert '-Wl,-soname,libggml-vulkan.so.0' in link
    link.remove('-Wl,--dependency-file=CMakeFiles/ggml-vulkan.dir/link.d')
    link[link.index(obj)]=str(out/'vk.o')
    lib=out/'libggml-vulkan.so.0'
    link[link.index('-o')+1]=str(lib)
    return out,cwd,cmd,link,lib
def build(kind):
    out,cwd,cmd,link,lib=prepare(kind)
    if lib.exists():raise ValueError('use a fresh output')
    before=sha(ORIGINAL)
    env=dict(PATH='/usr/bin:/bin',HOME=str(Path.home()),TMPDIR=str(out),LANG='C.UTF-8')
    with (out/'build.log').open('w') as f:
        for argv in (cmd,link):
            sp.run(argv,env=env,cwd=cwd,check=True,stdout=f,stderr=sp.STDOUT)
    if sha(ORIGINAL)!=before:raise ValueError('original changed')
    data={'kind':kind,'baseline':before,'source':sha(SRC),'derived':sha(out/SRC.name),'lib':sha(lib)}
    (out/'build.json').write_text(json.dumps(data,indent=2)+'\n')
    print(kind,'built',lib.stat().st_size,'bytes, baseline identical:',before==data['lib'])
if __name__=='__main__':
    os.umask(0o077)
    for k in sys.argv[1:]:
        if k.startswith('plan-'):prepare(k[5:])
        else:build(k)
