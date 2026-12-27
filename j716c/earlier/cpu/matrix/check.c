// SPDX-License-Identifier: MIT
#include <errno.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <math.h>
#include <stdbool.h>
#include <time.h>
#include <sched.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdalign.h>

extern int available(void);
extern int product(const float*,const float*,float*,unsigned,unsigned,unsigned,float*,int);
#define SZ 256
#define LEN (SZ*SZ)
#define BYTES (LEN*sizeof(float))

static double timestamp(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC,&ts);
    return ts.tv_sec+1e-9*ts.tv_nsec;
}
// Same arithmetic, order and block size as benchmarks/src/cpubench.c, kernel k_sgemm.
__attribute__((noinline)) static void base(const float *restrict A,const float *restrict B,float *restrict C){
    memset(C,0,BYTES);
    for(int ii=0;ii<SZ;ii+=64)
        for (int kk=0;kk<SZ;kk+=64)
            for(int i=ii;i<ii+64;i++)
                for(int k=kk;k<kk+64;k++) {
                    const float a=A[i*SZ+k];
                    float *c=&C[i*SZ];
                    const float *b=&B[k*SZ];
                    for(int j=0;j<SZ;j++)c[j]+=a*b[j];
                }
    __asm__ volatile("" ::: "memory");
}
static float *allocmem(size_t bytes) {
    float *ptr=aligned_alloc(128,bytes);
    if(!ptr)abort();
    return ptr;
}
static uint32_t hashword(uint32_t a){
    a=(a^(a>>16))*0x7feb352du;
    a=(a^(a>>15))*0x846ca68bu;
    return a^(a>>16);
}
static void init(float *a, float *b,unsigned seed) {
    for(unsigned i=0;i<LEN;i++){
        a[i]=seed?((int)(hashword(i+179*seed)%1999)-999)*.0121f:(i%7)*.1f;
        b[i]=seed?((int)(hashword(i+317*seed)%1979)-997)*.0117f:(i%5)*.2f;
    }
}
static uint64_t digest(const float *c){
    uint64_t h=0x45f09accd3ull;
    for(int i=0;i<LEN;i++){
        uint32_t v;
        memcpy(&v,c+i,4);
        h=(h^v)*1099511628211ull;
    }
    return h;
}
static int test(void) {
    float *a=allocmem(BYTES),*b=allocmem(BYTES),*ref=allocmem(BYTES),*c=allocmem(BYTES),*temp=allocmem(BYTES*2);
    for(unsigned i=0;i<6;i++) {
        init(a,b,i); base(a,b,ref);
        for(int pack=0;pack<=1;pack++) {
            memset(c,0xff,BYTES);
            if(product(a,b,c,SZ,SZ,SZ,temp,pack)!=0)return 10;
            if(memcmp(c,ref,BYTES)) {
                int wrong=0;
                for(int e=0;e<LEN;e++)if(c[e]!=ref[e]){
                    if(wrong==0)fprintf(stderr,"index %d: %a %a\n",e,(double)c[e],(double)ref[e]);
                    wrong++;
                }
                fprintf(stderr,"%u test %d wrong values\n",i,wrong);return 11;
            }
        }
    }
    free(a);free(b);free(c);free(ref);free(temp);
    printf("All %d FP32 values agreed.\n",12*LEN);
    return 0;
}
static pthread_barrier_t start;
static unsigned mode,workers,jobs,pinning;
static atomic_uint next=0;
static const int pin[]={2,8,15,4,9,16,3,11,14,0,10,17,5,6,13,1,7,12};
struct task{
    alignas(128) int id,from,to;
    unsigned calls;
    double done;
    uint64_t digest;
};
static void *worker(void*ptr){
    struct task *t=ptr;
    if(pinning) {
        int index=(workers==1 && pinning==1)?2:t->id;
        if(pinning==2)index=(index+1)%3;
        cpu_set_t cpus;
        CPU_ZERO(&cpus);
        CPU_SET(pin[index],&cpus);
        if(pthread_setaffinity_np(pthread_self(),sizeof cpus,&cpus))exit(12);
    }
    float *a=allocmem(BYTES), *b=allocmem(BYTES),*c=allocmem(BYTES),*temp=allocmem(2*BYTES);
    init(a,b,0);
    base(a,b,c);
    const uint64_t ref=digest(c);
    if(mode && (product(a,b,c,SZ,SZ,SZ,temp,mode-1)||digest(c)!=ref))exit(14);
    t->from=sched_getcpu();
    pthread_barrier_wait(&start);
    unsigned count=0;
    while(atomic_fetch_add_explicit(&next,1,memory_order_relaxed)<jobs) {
        if(mode==0)base(a,b,c);
        else if(product(a,b,c,SZ,SZ,SZ,temp,mode-1))exit(15);
        __asm__ volatile("" ::: "memory");
        count++;
    }
    t->done=timestamp(); t->to=sched_getcpu(); t->calls=count;t->digest=digest(c);
    if(!count || t->digest!=ref)exit(16);
    free(a);free(b);free(c);free(temp);
    return NULL;
}
int main(int argc,char **argv){
    if(!available())return 17;
    if(argc==2&&!strcmp(argv[1],"--check"))return test();
    if(argc!=5)return 2;
    mode=atoi(argv[1]);workers=atoi(argv[2]);jobs=atoi(argv[3]);pinning=atoi(argv[4]);
    if(mode>2 || !workers ||workers>18 ||jobs<90||jobs>90000||pinning>2||
       (pinning==2&&workers>3))return 3;
    struct task t[18]={{0}};pthread_t h[18];
    if(pthread_barrier_init(&start,NULL,workers+1))return 4;
    for(unsigned i=0;i<workers;i++){
        t[i].id=i;
        if(pthread_create(h+i,NULL,worker,t+i))return 5;
    }
    double t0=timestamp(),t1=0;
    pthread_barrier_wait(&start);
    unsigned sum=0;
    for(unsigned i=0;i<workers;i++){
        if(pthread_join(h[i],NULL))return 6;
        sum+=t[i].calls;
        if(t[i].done>t1)t1=t[i].done;
        if(t[i].digest!=t[0].digest)return 7;
    }
    if(sum!=jobs||t0>=t1)return 8;
    printf("{\"mode\":%u,\"threads\":%u,\"products\":%u,\"pin\":%u,\"digest\":\"%016llx\","
           "\"s\":%.9f,\"rate\":%.6f,\"workers\":[",mode,workers,jobs,pinning,
            (unsigned long long)t[0].digest,t1-t0,(double)sum*2*SZ*SZ*SZ*1e-9/(t1-t0));
    for(unsigned i=0;i<workers;i++)
        printf("%s[%d,%d,%u]",i?",":"",t[i].from,t[i].to,t[i].calls);
    puts("]}");return 0;
}
