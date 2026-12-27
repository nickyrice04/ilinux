#define _POSIX_C_SOURCE 200809L
#include <stdint.h>
#include <time.h>
#include <stdio.h>
extern uint32_t tile(uint32_t,unsigned);
static uint32_t control(uint32_t seed,unsigned n){
    uint32_t total=0;
    for(unsigned i=0;i<n;i++){
        uint32_t v=seed+0x7f4a7c15u*i;
        for(unsigned j=1;j<=32;j++){
            v=(v^(v>>16))*0x7feb352du;
            v=(v^(v>>15))*0x846ca68bu;
            v+=j;
        }
        total+=v;
    }
    return total;
}
static double seconds(void){
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t))return -1;
    return t.tv_sec+t.tv_nsec*1.e-9;
}
int main(void){
    uint32_t state=2010;
    for(unsigned n=0;n<1024;n++){
        state=1664525u*state+1013904223u;
        unsigned count=n<512?n:(n<768?1024:n<896?8192:state%8193u);
        if(tile(state,count)!=control(state,count))return 1;
    }
    uint32_t sum=0;
    double start=seconds();
    for(unsigned k=0;k<4096;k++)sum+=tile(0x7b627939u+0x9e3779b9u*k,8192);
    printf("1024 checks, %.2f blocks/s, checksum %u\n",4096/(seconds()-start),sum);
    return 0;
}
