// SPDX-License-Identifier: MIT
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
enum {K_COPY,K_SCALE,K_ADD,K_TRIAD};
#include "stream.h"
enum {N=1088};
_Alignas(128) static double x[N],y[N],dst[N],ref[N];
static uint64_t key=0x97bed7d02ee5b930ULL;
static double number(void) {
    key=key*6364136223846793005ULL+1;
    return (double)(key>>11)*0x1p-52-1;
}
static void run(int op,size_t offset,size_t n,double s) {
    const double *a=x+(n%8);
    const double *b=y+(n%13);
    double *c=dst+offset;
    const size_t lo=(n%9), hi=lo+n;
    for (size_t i=0;i<N;i++) ref[i]=dst[i]=number();
    for (size_t i=lo;i<hi;i++) {
        double u=a[i],v=b[i];
        ref[offset+i]=op==K_COPY ? u : op==K_SCALE ? s*u : op==K_ADD ? u+v : __builtin_fma(v,s,u);
    }
    switch(op) {
        case K_COPY: stream_segment(K_COPY,c,a,NULL,lo,hi,s);break;
        case K_SCALE: stream_segment(K_SCALE,c,a,NULL,lo,hi,s);break;
        case K_ADD: stream_segment(K_ADD,c,a,b,lo,hi,s);break;
        case K_TRIAD: stream_segment(K_TRIAD,c,a,b,lo,hi,s);break;
        default:abort();
    }
    if(memcmp(ref,dst,sizeof(ref))) {
        fprintf(stderr,"Mismatch op=%d offset=%zu n=%zu\n",op,offset,n);
        exit(1);
    }
}
int main(void) {
    unsigned tests=0;
    for (size_t i=0;i<N;i++) {x[i]=number();y[i]=number();}
    for (int op=0;op<=K_TRIAD;op++) for (size_t off=0;off<16;off++) {
        for (size_t n=0;n<97;n++) {run(op,off,n,3.);tests++;}
        for (size_t n=127;n<1025;n+=13) {run(op,off,n,number());tests++;}
    }
    printf("%u checks passed\n",tests);
    return 0;
}
