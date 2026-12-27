// SPDX-License-Identifier: MIT
// Library entry point. The main thread contributes work and all created threads
// are joined before buffers are released. No CPU affinity or priority changes.
#include <pthread.h>
#include <stdint.h>
#include <stdatomic.h>
#include <stdlib.h>

extern int available(void);
extern int product(const float *,const float *,float *,unsigned,unsigned,unsigned,float *,int);
struct job {
    const float *a, *b;
    float *c;
    unsigned m,n,k,batch,share_a,share_b,strip,per;
    _Atomic unsigned next;
    _Atomic int failed;
};
static void *run(void *ptr) {
    struct job *q=ptr;
    size_t k=q->k, m=q->m, n=q->n;
    float *scratch=aligned_alloc(128,sizeof(float)*q->strip*k);
    if(!scratch) {atomic_store(&q->failed,-2);return NULL;}
    while(!atomic_load_explicit(&q->failed,memory_order_relaxed)){
        unsigned ticket=atomic_fetch_add_explicit(&q->next,1,memory_order_relaxed);
        unsigned index=ticket/q->per;
        if(index>=q->batch)break;
        unsigned i=(ticket%q->per)*q->strip;
        unsigned rows=m-i < q->strip ? m-i : q->strip;
        const float *a=q->a+((q->share_a?0:index*m)+i)*k;
        const float *b=q->b+(q->share_b?0:index*k*n);
        float *c=q->c+(index*m+i)*n;
        if(product(a,b,c,rows,n,k,scratch,0)!=0)atomic_store(&q->failed,-3);
    }
    free(scratch);
    return NULL;
}
__attribute__((visibility("default")))
int batch_product(const float *a,const float *b,float *c,
                  unsigned m,unsigned n,unsigned k,unsigned batch,
                  int share_a,int share_b,unsigned workers) {
    if(!available() || !a || !b || !c || !m || !n || !k || m%32 || n%32 || k%16 ||
       m>8192 || n>8192 || k>8192 || !batch || batch>1048576 || workers>18) return -1;
    const uint64_t macs=(uint64_t)batch*m*n*k;
    if(!workers)workers=macs<(1ull<<27)?1:macs<(1ull<<29)?4:12;
    unsigned rows_per_worker=32*((m/32*batch+workers-1)/workers);
    unsigned strip=rows_per_worker>256?256:rows_per_worker;
    if(strip>m)strip=m;
    struct job q={.a=a,.b=b,.c=c,.m=m,.n=n,.k=k,.batch=batch,.share_a=share_a,
        .share_b=share_b,.strip=strip,.per=(m+strip-1)/strip,.next=0,.failed=0};
    pthread_t threads[17];
    unsigned launched=0;
    for(unsigned t=1;t<workers && t<batch*q.per;t++){
        if(pthread_create(threads+launched,NULL,run,&q))break;
        ++launched;
    }
    run(&q);
    for(unsigned t=0;t<launched;t++) if(pthread_join(threads[t],NULL))abort();
    return atomic_load(&q.failed);
}
