/* SPDX-License-Identifier: MIT
 * Synthetic engine-shaped work with a deterministic output check.
 * One serial step followed by 3 parallel loops, including an integer reduction.
 * Deliberately no SIMD intrinsics or spin/sleep behavior inside a worker.
 */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <time.h>
#include <stdio.h>
#include <stdint.h>
#include <inttypes.h>
#include <stdlib.h>
#include <string.h>
#include <omp.h>

typedef struct {uint32_t x,y,z,w;} Item;
static uint64_t nanos(clockid_t c){
    struct timespec ts;
    if(clock_gettime(c,&ts))abort();
    return ts.tv_sec*UINT64_C(1000000000)+ts.tv_nsec;
}
static void sleep_until(uint64_t target){
    struct timespec ts={(time_t)(target/1000000000),target%1000000000};
    int e;
    do {e=clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&ts,NULL);}while(e==EINTR);
    if(e)abort();
}
static uint32_t mix(uint32_t a){
    a^=a>>16; a*=0x7feb352dU; a^=a>>15; a*=0x846ca68bU; a^=a>>16;
    return a;
}
static uint32_t serial(uint32_t seed,int iterations){
    for(int k=0;k<iterations;k++)seed=mix(seed+773+3*k);
    return seed;
}
static int getnum(const char *s,int lower,int high){
    char *tail=NULL;
    long n=strtol(s,&tail,10);
    if(!tail || tail==s || *tail || n<lower || n>high)exit(81);
    return n;
}
int main(int argc,char **argv){
    if(argc!=6)return 5;
    int count=getnum(argv[1],128,1<<24),frames=getnum(argv[2],2,100000),
        cadence=getnum(argv[3],0,500),before=getnum(argv[4],0,200000),
        loops=getnum(argv[5],1,512);
    uint64_t begin=nanos(CLOCK_MONOTONIC),cpu=nanos(CLOCK_PROCESS_CPUTIME_ID);
    int threads=0;
    Item *src=calloc(count,sizeof(Item)),*dest=calloc(count,sizeof(Item));
    uint32_t *tags=calloc(count,sizeof(uint32_t));
    uint64_t *times=calloc(frames*2,sizeof(uint64_t));
    if(!src||!dest||!tags||!times)return 11;
    for(int i=0;i<count;i++)src[i]=(Item){mix(i),mix(i^31),mix(i^703),mix(i^971)};
    uint64_t check=0;
    #pragma omp parallel
    {
        #pragma omp single
        threads=omp_get_num_threads();
    }
    uint64_t start=nanos(CLOCK_MONOTONIC);
    for(int n=0;n<frames;n++){
        uint64_t target=cadence?start+UINT64_C(1000000000)*n/cadence:0;
        if(cadence && nanos(CLOCK_MONOTONIC)<target)sleep_until(target);
        uint64_t t0=nanos(CLOCK_MONOTONIC);
        uint32_t salt=serial((uint32_t)check+n,before);
        #pragma omp parallel for schedule(static)
        for(int i=0;i<count;i++){
            Item a=src[i];
            uint32_t x=a.x,y=a.y,z=a.z,w=a.w;
            for(int j=0;j<loops;j++){
                x+=salt+(y^(z>>5));y+=(z^(w>>9))+17;
                z+=w^(x<<3);w+= x^(y<<7);
                x=(x<<7)|(x>>25); z=(z<<11)|(z>>21);
            }
            dest[i]=(Item){x,y,z,w};
        }
        #pragma omp parallel for schedule(static)
        for(int i=0;i<count;i++){
            Item a=dest[i];
            uint32_t depth=a.z>>9;
            uint32_t inside=((a.x>>10)<depth)&&((a.y>>10)<depth);
            uint32_t cell=(a.x>>22)+(a.y>>22)*1024+(depth>>16)*1048576;
            tags[i]=inside?mix(cell^a.w):cell;
        }
        uint64_t sum=0;
        #pragma omp parallel for schedule(static) reduction(+:sum)
        for(int i=0;i<count;i++){
            sum+=mix(tags[i]^tags[i+1==count?0:i+1]^dest[i].z);
        }
        Item *tmp=src;src=dest;dest=tmp;
        check=check*UINT64_C(0x9e3779b97f4a7c15)+sum;
        times[2*n]=t0-start;
        times[2*n+1]=nanos(CLOCK_MONOTONIC)-start;
    }
    uint64_t stop=nanos(CLOCK_MONOTONIC),cost=nanos(CLOCK_PROCESS_CPUTIME_ID)-cpu;
    if(threads<=0||threads>18||!check)return 9;
    printf("{\"threads\":%d,\"count\":%d,\"frames\":%d,\"cadence\":%d,\"serial\":%d,\"loops\":%d,"
            "\"total_ns\":%"PRIu64",\"setup_ns\":%"PRIu64",\"work_ns\":%"PRIu64","
            "\"cpu_ns\":%"PRIu64",\"digest\":\"%016"PRIx64"\",\"times\":[",
            threads,count,frames,cadence,before,loops,stop-begin,start-begin,stop-start,cost,check);
    for(int n=0;n<frames;n++){
        printf("%s[%"PRIu64",%"PRIu64"]",n?",":"",times[2*n],times[2*n+1]);
    }
    printf("]}\n");
    free(times);free(tags);free(dest);free(src);
    return 0;
}
