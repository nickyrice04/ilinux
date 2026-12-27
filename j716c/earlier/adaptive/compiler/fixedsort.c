// SPDX-License-Identifier: MIT
// This separate diagnostic includes the same quicksort and unsorted input as
// cpubench. Verify every sorted element against libc before the timed control.
#define main original_cpu_main
#include "cpubench.c"
#undef main
#include <inttypes.h>
#include <math.h>
static int compare_u32(const void *a,const void *b) {
    uint32_t x=*(const uint32_t*)a,y=*(const uint32_t*)b;
    return (x>y)-(x<y);
}
static int check_outputs(void) {
    uint32_t *a=malloc(SORT_N*sizeof *a),*b=malloc(SORT_N*sizeof *b);
    if (!a || !b) return 3;
    uint64_t seed=0x1234567ull;
    for(int n=0;n<6;n++) {
        for(long j=0;j<SORT_N;j++) {
            seed^=seed<<13;seed^=seed>>7;seed^=seed<<17;
            a[j]=(uint32_t)seed;
        }
        memcpy(b,a,SORT_N*sizeof *a);
        qs(a,0,SORT_N-1);
        qsort(b,SORT_N,sizeof *b,compare_u32);
        if(memcmp(a,b,SORT_N*sizeof *a))return 4;
    }
    free(b);free(a);
    puts("six complete arrays matched");
    return 0;
}
int main(int argc,char **argv) {
    if(argc==2 && strcmp(argv[1],"--check")==0)return check_outputs();
    if(argc!=2)return 2;
    int passes=atoi(argv[1]);
    if(passes<1 || passes>512)return 2;
    int begin=cur_cpu();
    double t=now();
    double sum=k_sort((uint64_t)passes);
    double seconds=now()-t;
    if(!isfinite(sum)||!(seconds>0))return 5;
    printf("{\"passes\":%d,\"count\":%u,\"s\":%.9f,\"rate\":%.8f,\"checksum\":%.0f,"
           "\"start_core\":%d,\"end_core\":%d}\n",passes,SORT_N,seconds,(double)passes*SORT_N/seconds/1e6,
           sum,begin,cur_cpu());
    return 0;
}
