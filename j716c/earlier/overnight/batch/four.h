// Four prompts already available, one trusted document, one process.
// The public interface buffers a whole group. No cache or output survives it.
#pragma once
#include <array>

namespace four {
using group = std::array<answer,4>;

inline bool fits(const std::vector<ids>& requests, int common, int limit, int ctx) {
    if (requests.size()!=4 || common<=0 || limit<1 || limit>128) return false;
    int n=int(requests[0].size());
    for (const auto &q:requests) {
        if (n!=int(q.size()) || common>=n || n+limit>ctx ||
            !std::equal(q.begin(),q.begin()+common,requests[0].begin())) return false;
    }
    return 4*(n-common)<=std::min(512,ctx) && common+4*(n-common+limit)<=ctx;
}

inline bool agree(const group &a,const group &b) {
    for (int q=0;q<4;q++)
        if (a[q].tokens!=b[q].tokens || a[q].stop!=b[q].stop) return false;
    return true;
}

struct scratch {
    llama_batch b;
    int capacity;
    explicit scratch(int size):b(llama_batch_init(size,0,1)),capacity(size) {
        check(b.token && b.n_seq_id && b.seq_id && b.pos && b.logits,"missing batch storage");
    }
    ~scratch(){llama_batch_free(b);}
    scratch(const scratch&)=delete;
    scratch& operator=(const scratch&)=delete;
    void append(int q,int pos,llama_token t,bool score) {
        check(b.n_tokens>=0 && b.n_tokens<capacity && q>=0 && q<4 && pos>=0 && pos<capacity,"bad four-way index");
        int k=b.n_tokens++;
        b.token[k]=t;
        b.n_seq_id[k]=1;
        b.seq_id[k][0]=q;
        b.pos[k]=pos;
        b.logits[k]=score;
    }
};

inline void verify_bounds(llama_memory_t mem,int q,int last) {
    check(llama_memory_seq_pos_max(mem,q)==last &&
          (last<0 || llama_memory_seq_pos_min(mem,q)==0),"bad sequence boundary");
}

inline group eval(engine &e, const std::vector<ids>& requests,int common,int size) {
    check(fits(requests,common,e.limit,size),"unsupported shape");
    scratch temp(size);
    auto &b=temp.b;
    llama_memory_clear(e.mem,false);
    for (int q=0;q<4;q++) verify_bounds(e.mem,q,-1);
    b.n_tokens=0;
    for (int i=0;i<common;i++) temp.append(0,i,requests[0][i],false);
    check(llama_decode(e.ctx,b)==0,"four-way prefix failed");
    llama_synchronize(e.ctx);
    verify_bounds(e.mem,0,common-1);
    for (int q=1;q<4;q++) {
        llama_memory_seq_cp(e.mem,0,q,0,common);
        verify_bounds(e.mem,q,common-1);
    }
    group answers{};
    const int n=int(requests[0].size());
    for (int k=0;k<e.limit;k++) {
        b.n_tokens=0;
        std::array<int,4> logit{-1,-1,-1,-1};
        const int last=n+k-1;
        for (int q=0;q<4;q++) {
            auto &a=answers[q];
            if (a.stop) continue;
            verify_bounds(e.mem,q,k?n+k-2:common-1);
            if (!k) {
                for (int j=common;j<n;j++) temp.append(q,j,requests[q][j],j==n-1);
            } else {
                check(int(a.tokens.size())==k,"incomplete prior step");
                temp.append(q,last,a.tokens.back(),true);
            }
            logit[q]=b.n_tokens-1;
        }
        if (!b.n_tokens) break;
        check(llama_decode(e.ctx,b)==0,"four-way decode failed");
        llama_synchronize(e.ctx);
        for (int q=0;q<4;q++) {
            if (logit[q]<0) continue;
            verify_bounds(e.mem,q,last);
            const float *scores=llama_get_logits_ith(e.ctx,logit[q]);
            llama_token t=eyelinux::select_token(scores,e.vocab);
            check(t>=0,"missing or nonfinite logits");
            if (llama_vocab_is_eog(e.voc,t)) answers[q].stop=true;
            else answers[q].tokens.push_back(t);
        }
    }
    llama_synchronize(e.ctx);
    llama_memory_clear(e.mem,false);
    for (int q=0;q<4;q++) verify_bounds(e.mem,q,-1);
    return answers;
}

// Only allow a four-row invocation. Unsupported shapes run as independent
// whole prompts. Any verification mismatch returns the independent group.
inline void run(llama_model* model,llama_context_params cp,std::vector<ids>& rows,
                const llama_vocab* voc,int vocab,int limit,int size,bool verify) {
    check(rows.size()==4,"--batch requires exactly four prompts");
    const int common=prefix(rows);
    bool supported=fits(rows,common,limit,size) && !llama_model_is_recurrent(model)
                    && !llama_model_is_hybrid(model);
    group best{};
    if (supported) {
        auto parallel=cp;
        parallel.n_seq_max=4;
        parallel.kv_unified=true;
        std::unique_ptr<llama_context,decltype(&llama_free)> ctx(llama_init_from_model(model,parallel),llama_free);
        check(ctx && llama_n_seq_max(ctx.get())==4 && int(llama_n_ctx_seq(ctx.get()))>=size &&
              int(llama_n_batch(ctx.get()))>=size,"unified KV unavailable");
        engine e{ctx.get(),llama_get_memory(ctx.get()),voc,vocab,limit};
        check(e.mem,"missing model state");
        best=eval(e,rows,common,size);
    }
    bool mismatch=false;
    if (!supported || verify) {
        std::unique_ptr<llama_context,decltype(&llama_free)> ctx(llama_init_from_model(model,cp),llama_free);
        check(ctx && int(llama_n_ctx(ctx.get()))>=size,"independent context unavailable");
        engine e{ctx.get(),llama_get_memory(ctx.get()),voc,vocab,limit};
        check(e.mem,"missing reference state");
        group ref{};
        for (int q=0;q<4;q++) ref[q]=e.generate(rows[q],0);
        mismatch=supported && !agree(best,ref);
        best=std::move(ref);
    }
    engine renderer{nullptr,nullptr,voc,vocab,limit};
    std::vector<std::string> out;
    for (int q=0;q<4;q++) {
        const auto &a=best[q];
        json row={{"tokens",a.tokens},{"text",renderer.render(a.tokens)},{"eog",a.stop},
                  {"input_tokens",rows[q].size()},{"reused_tokens",supported && !mismatch && q ? common:0},
                  {"compared",supported && verify},{"mismatch",mismatch},
                  {"strategy",supported && !mismatch ? "four":"whole"}};
        out.push_back(row.dump(-1,' ',false,json::error_handler_t::replace));
    }
    for (const auto &s:out) std::cout<<s<<'\n';
}
inline void tests() {
    std::vector<ids> v{{1,2,3},{1,2,4},{1,2,5},{1,2,6}};
    check(fits(v,prefix(v),1,10) && !fits(v,2,1,9),"context bounds");
    check(!fits(v,3,1,32) && !fits(v,0,1,32),"fresh logits");
    auto changed=v;
    ++changed[2][1];
    check(!fits(changed,2,1,24),"one shared token changed");
    changed[2].push_back(4);
    check(!fits(changed,1,1,24),"unequal lengths");
    check(!fits({v[0],v[1]},1,1,24),"wrong group size");
    group a{},b{};
    check(agree(a,b),"equal empty responses");
    b[2].stop=true;
    check(!agree(a,b),"stop mismatch");
    b[2].stop=false;b[3].tokens.push_back(4);
    check(!agree(a,b),"ID mismatch");
}
}
