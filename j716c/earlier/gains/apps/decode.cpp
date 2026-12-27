// SPDX-License-Identifier: MIT
// Fixed generated prompts and full vocabulary checks. No tokenizer or user inputs.
#include "llama.h"
#include "ggml.h"
#include "ggml-backend.h"
#include <openssl/evp.h>
#include <time.h>
#include <cstdio>
#include <cstdlib>
#include <vector>
#include <cmath>
#include <atomic>
#include <cstring>
#include <algorithm>
#include <cstdint>
#include <string>
#include <memory>
#include <inttypes.h>
int llama_build_number();
const char * llama_commit();
static std::atomic<bool> any_offload(false);
static void capture(ggml_log_level, const char * msg, void *) {
    if(msg && std::strstr(msg,"offloaded ") && !std::strstr(msg,"offloaded 0/")) any_offload=true;
}
static void need(bool ok,const char * what) {
    if(!ok){std::fprintf(stderr,"invalid %s\n",what);std::exit(4);}
}
static uint64_t now(clockid_t clock=CLOCK_MONOTONIC) {
    timespec t{};
    need(clock_gettime(clock,&t)==0,"clock");
    return static_cast<uint64_t>(t.tv_sec)*1000000000+t.tv_nsec;
}
struct Digest {
    std::unique_ptr<EVP_MD_CTX,decltype(&EVP_MD_CTX_free)> ctx{EVP_MD_CTX_new(),EVP_MD_CTX_free};
    Digest(){need(ctx && EVP_DigestInit_ex(ctx.get(), EVP_sha256(),nullptr)==1,"digest init");}
    void add(const void * p,size_t len){need(EVP_DigestUpdate(ctx.get(),p,len)==1,"digest update");}
    std::string finish() {
        unsigned char bytes[32];
        unsigned int n=0;
        need(EVP_DigestFinal_ex(ctx.get(),bytes,&n)==1 && n==32,"digest end");
        std::string out;
        for(auto b : bytes) {
            out+="0123456789abcdef"[b>>4]; out+="0123456789abcdef"[b&15];
        }
        return out;
    }
};
static int number(const char * s,int maximum) {
    char *tail=nullptr;
    long n=std::strtol(s,&tail,10);
    need(tail && tail!=s && !*tail && n>=1 && n<=maximum,"parameter");
    return static_cast<int>(n);
}
int main(int argc,char ** argv) {
    need(argc==7,"arguments");
    uint64_t start=now(),cpu=now(CLOCK_PROCESS_CPUTIME_ID);
    int nt=number(argv[2],18),ntp=number(argv[3],18),pp=number(argv[4],1024),gen=number(argv[5],512);
    int r=number(argv[6],16);
    auto version=std::string(llama_commit()).substr(0,9);
    need(llama_build_number()==10280 && version=="61881b1f7","version");
    llama_log_set(capture,nullptr);
    ggml_log_set(capture,nullptr);
    ggml_backend_load_all();
    llama_backend_init();
    ggml_backend_dev_t devs[]={nullptr};
    auto mp=llama_model_default_params();
    mp.devices=devs;mp.n_gpu_layers=0;mp.split_mode=LLAMA_SPLIT_MODE_NONE;
    mp.load_mode=LLAMA_LOAD_MODE_MMAP;
    auto model=llama_model_load_from_file(argv[1],mp);
    need(model && !any_offload,"CPU model");
    const auto *v=llama_model_get_vocab(model);
    const int size=llama_vocab_n_tokens(v);
    need(size==128256 && llama_vocab_bos(v)==1,"fixture");
    auto cp=llama_context_default_params();
    cp.n_ctx=2048;cp.n_batch=2048;cp.n_ubatch=512;cp.n_seq_max=1;
    cp.n_threads=nt;cp.n_threads_batch=ntp;
    cp.type_k=cp.type_v=GGML_TYPE_F16;
    cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_DISABLED;
    cp.offload_kqv=false;cp.op_offload=false;cp.no_perf=true;
    auto ctx=llama_init_from_model(model,cp);
    need(ctx && llama_n_ctx(ctx)==2048 && llama_n_threads(ctx)==nt &&
         llama_n_threads_batch(ctx)==ntp && !any_offload,"context");
    auto mem=llama_get_memory(ctx);
    need(mem,"cache");
    std::vector<llama_token> prompt(pp);
    Digest inputs,tokens,numerical;
    uint32_t rng=0x45594531;
    uint64_t setup=now()-start;
    std::vector<uint64_t> times,first;
    for(int k=0;k<r;k++) {
        llama_memory_clear(mem,true);
        prompt[0]=1;
        for(int i=1;i<pp;i++){
            rng^=rng<<13; rng^=rng>>17; rng^=rng<<5;
            prompt[i]=259+rng%(size-259);
        }
        inputs.add(prompt.data(),prompt.size()*sizeof(llama_token));
        auto batch=llama_batch_get_one(prompt.data(),pp);
        llama_token next=0;
        for(int step=0;step<=gen;step++){
            uint64_t before=now();
            if(step>0)batch=llama_batch_get_one(&next,1);
            need(llama_decode(ctx,batch)==0,"decode");
            auto logits=llama_get_logits_ith(ctx,-1);
            need(logits,"logits");
            int top=0;
            for(int i=0;i<size;i++){
                need(std::isfinite(logits[i]),"nonfinite");
                if(logits[i]>logits[top])top=i;
            }
            next=top;
            tokens.add(&next,sizeof(next));
            // Check the whole distribution at the prompt and two distinct subsequent steps.
            if(step==0 || step==1 || step==gen)numerical.add(logits,size*sizeof(float));
            uint64_t elapsed=now()-before;
            if(step==0)first.push_back(elapsed); else times.push_back(elapsed);
        }
    }
    need(!any_offload,"offload");
    llama_free(ctx);llama_model_free(model);llama_backend_free();
    auto elapsed=now()-start,busy=now(CLOCK_PROCESS_CPUTIME_ID)-cpu;
    std::printf("{\"build\":10280,\"commit\":\"%s\",\"threads\":%d,\"batch_threads\":%d,"
                "\"prompt\":%d,\"steps\":%d,\"reps\":%d,\"input\":\"%s\",\"output\":\"%s\","
                "\"logits\":\"%s\",\"elapsed\":%" PRIu64 ",\"cpu\":%" PRIu64 ",\"setup\":%" PRIu64 ",\"first\":[",
                version.c_str(),nt,ntp,pp,gen,r,inputs.finish().c_str(),tokens.finish().c_str(),
                numerical.finish().c_str(),elapsed,busy,setup);
    for(size_t i=0;i<first.size();i++) std::printf("%s%" PRIu64,i?",":"",first[i]);
    std::printf("],\"tokens\":[");
    for(size_t i=0;i<times.size();i++) std::printf("%s%" PRIu64,i?",":"",times[i]);
    std::puts("]}");
    return std::fflush(stdout)||std::ferror(stdout);
}
