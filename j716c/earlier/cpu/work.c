// SPDX-License-Identifier: MIT
// Same NEON arithmetic and reduction as Eyelinux's k_fma. Fixed, checked work.
#define main original_cpubench_main
#include "cpubench.c"
#undef main
#include <errno.h>
#include <math.h>
#include <inttypes.h>
#include <stdalign.h>
#include "rotate.h"
enum { NCPU=18, N=1<<20 };
typedef double (*bench)(uint64_t);
static bench volatile functions[] = {k_fma, rotated, rotated4, rotated8};
static pthread_barrier_t barrier;
static _Atomic unsigned ticket=0;
static unsigned jobs, policy, kernel, nthreads;
struct slot {
    alignas(128) unsigned id, count;
    int from,to;
    double start,finish,work,checksum;
};
static double expected;
static void *run(void *arg) {
    struct slot *s=arg;
    if (policy & 2) {
        cpu_set_t mask;
        CPU_ZERO(&mask);
        CPU_SET(nthreads==1 ? 15 : s->id,&mask);
        if (pthread_setaffinity_np(pthread_self(),sizeof mask,&mask)) _exit(21);
    }
    bench fn=functions[kernel];
    pthread_barrier_wait(&barrier);
    s->start=now();
    s->from=sched_getcpu();
    unsigned count=0;
    double sum=0;
    for (;;) {
        if (policy & 1) {
            if (atomic_fetch_add_explicit(&ticket,1,memory_order_relaxed)>=jobs) break;
        } else if (count==jobs/nthreads) break;
        double x=fn(N);
        if (!(x==expected)) _exit(22);
        sum+=x;
        count++;
    }
    s->to=sched_getcpu();
    s->finish=now();
    s->count=count;
    s->checksum=sum;
    return NULL;
}
static void validate(void) {
    const uint64_t test[]={1,2,3,4,7,8,9,31,256,997,1781,65536,299999,N,N+5};
    for (unsigned k=0;k<sizeof(test)/sizeof(*test);k++) {
        double control=functions[0](test[k]);
        if (control<=0 || !isfinite(control)) exit(23);
        for(unsigned i=1;i<4;i++) if(functions[i](test[k])!=control) exit(24);
    }
    printf("checked 45 arithmetic comparisons\n");
}
int main(int argc,char **argv) {
    if(argc==2 && !strcmp(argv[1],"--check")) { validate();return 0; }
    if(argc!=5) return 2;
    kernel=atoi(argv[1]); policy=atoi(argv[2]); nthreads=atoi(argv[3]); jobs=atoi(argv[4]);
    if(kernel>3||policy>3|| (nthreads!=1 && nthreads!=6 && nthreads!=12 && nthreads!=18) ||
       !jobs || jobs%nthreads || jobs>nthreads*1800) return 3;
    expected=functions[0](N);
    if(!isfinite(expected) || expected<=0) return 4;
    struct slot slots[NCPU]={0};
    pthread_t h[NCPU];
    if (pthread_barrier_init(&barrier,NULL,nthreads+1)) return 5;
    for(unsigned i=0;i<nthreads;i++) {
        slots[i].id=i;
        if (pthread_create(h+i,NULL,run,slots+i)) return 6;
    }
    double start=now(),finish=0,total=0;
    pthread_barrier_wait(&barrier);
    unsigned n=0;
    for(unsigned i=0;i<nthreads;i++) {
        if(pthread_join(h[i],NULL))return 7;
        if(slots[i].finish>finish)finish=slots[i].finish;
        total+=slots[i].checksum;
        n+=slots[i].count;
        if(slots[i].count==0)return 8;
    }
    pthread_barrier_destroy(&barrier);
    if(n!=jobs || total!=expected*jobs || finish<=start) return 9;
    printf("{\"kernel\":%u,\"policy\":%u,\"threads\":%u,\"chunks\":%u,\"iters\":%d,"
           "\"checksum\":%.0f,\"t0\":%.9f,\"t1\":%.9f,\"GFLOPs\":%.9f,\"rate\":%.6f,\"workers\":[",
           kernel,policy,nthreads,n,N,total,start,finish,192e-9*N*jobs,192e-9*N*jobs/(finish-start));
    for(unsigned i=0;i<nthreads;i++) {
        struct slot s=slots[i];
        printf("%s[%d,%d,%u,%.6f]",i?",":"",s.from,s.to,s.count,s.finish-s.start);
    }
    puts("]}");
    return 0;
}
