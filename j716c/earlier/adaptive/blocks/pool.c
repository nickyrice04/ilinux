// SPDX-License-Identifier: MIT
// Same integer block as benchmarks/match/pace.c. No caching. Split independent
// blocks over a pool, check every output and fold checksums in the original order.
#define _POSIX_C_SOURCE 200809L
#include <inttypes.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

enum { ROW=8192, ROUNDS=32, VARIANTS=8, SIZE=131072, CHUNK=16, STAGES=6 };
#include "exact-block.h"
static const uint32_t reference[VARIANTS]={2494026416u,2328116563u,2176839755u,516670331u,
    4113660931u,493763133u,3109234379u,3328982043u};
static const unsigned limits[STAGES]={8,64,512,4096,32768,SIZE};
static volatile uint32_t seed[VARIANTS];
static _Alignas(128) uint32_t output[SIZE];
static _Alignas(128) _Atomic unsigned cursor;
static _Alignas(128) pthread_barrier_t phase;
static _Alignas(128) unsigned per_thread[18];

static uint64_t stamp(clockid_t clock) {
    struct timespec t;
    if (clock_gettime(clock,&t)) abort();
    return t.tv_sec*UINT64_C(1000000000)+t.tv_nsec;
}
static void meet(void) {
    int r=pthread_barrier_wait(&phase);
    if (r!=0 && r!=PTHREAD_BARRIER_SERIAL_THREAD) abort();
}
static void part(unsigned lane, unsigned end) {
    unsigned count=0;
    for (;;) {
        unsigned a=atomic_fetch_add_explicit(&cursor,CHUNK,memory_order_relaxed);
        if (a>=end) break;
        unsigned b=a+CHUNK<end?a+CHUNK:end;
        for (unsigned j=a;j<b;++j) {
            uint32_t salt=seed[j%VARIANTS];
            output[j]=block(salt,ROW);
        }
        count+=b-a;
    }
    per_thread[lane]+=count;
}
static void *worker(void *arg) {
    for (unsigned i=0;i<STAGES;++i) {
        meet();
        part((uintptr_t)arg,limits[i]);
        meet();
    }
    return NULL;
}
int main(int argc,char **argv) {
    if (argc!=2) return 2;
    unsigned threads=atoi(argv[1]);
    if (!threads || threads>18) return 2;
    for (unsigned k=0;k<VARIANTS;++k)
        seed[k]=0x7b627939u+0x9e3779b9u*k;
    uint64_t times[STAGES],start=stamp(CLOCK_MONOTONIC),cpu=stamp(CLOCK_PROCESS_CPUTIME_ID);
    pthread_t pool[18];
    if (pthread_barrier_init(&phase,NULL,threads)) return 3;
    for (unsigned i=1;i<threads;++i)
        if (pthread_create(&pool[i],NULL,worker,(void *)(uintptr_t)i)) return 4;
    uint32_t checksum=0;
    for (unsigned i=0;i<STAGES;++i) {
        unsigned a=i?limits[i-1]:0;
        atomic_store_explicit(&cursor,a,memory_order_relaxed);
        meet();
        part(0,limits[i]);
        meet();
        for (unsigned j=a;j<limits[i];++j) {
            if (output[j]!=reference[j%VARIANTS]) return 5;
            checksum=checksum*16777619u^output[j];
        }
        times[i]=stamp(CLOCK_MONOTONIC)-start;
    }
    unsigned total=per_thread[0];
    for (unsigned i=1;i<threads;++i) {
        if (pthread_join(pool[i],NULL)) return 6;
        total+=per_thread[i];
    }
    if (pthread_barrier_destroy(&phase) || total!=SIZE || checksum!=17465344u) return 7;
    uint64_t elapsed=stamp(CLOCK_MONOTONIC)-start;
    printf("{\"threads\":%u,\"blocks\":%u,\"checksum\":%u,\"elapsed_ns\":%" PRIu64 ","
           "\"cpu_ns\":%" PRIu64 ",\"milestones_ns\":[",
           threads,total,checksum,elapsed,stamp(CLOCK_PROCESS_CPUTIME_ID)-cpu);
    for (unsigned i=0;i<STAGES;++i) printf("%s%" PRIu64,i?",":"",times[i]);
    printf("],\"counts\":[");
    for (unsigned i=0;i<threads;++i) printf("%s%u",i?",":"",per_thread[i]);
    puts("]}");
    return ferror(stdout)!=0;
}
