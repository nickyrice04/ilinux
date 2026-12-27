// SPDX-License-Identifier: MIT
// Private experiment for disjoint, naturally aligned double arrays on AArch64.
// The caller supplies K_COPY, K_SCALE, K_ADD, K_TRIAD and the compile-time hints.
// Each operation completes before the next original barrier. No fused passes.
#pragma once
#include <arm_neon.h>
#include <stddef.h>
#include <stdint.h>

typedef struct {float64x2_t a,b;} twoq;
#define INLINE __attribute__((always_inline)) static inline

INLINE twoq read4(const double *p) {
    twoq z;
#if LOAD_HINT
    __asm__ volatile("ldnp %q0, %q1, [%2]"
        : "=&w"(z.a), "=&w"(z.b) : "r"(p), "m"(*(const double (*)[4])p));
#else
    z.a=vld1q_f64(p);
    z.b=vld1q_f64(p+2);
#endif
    return z;
}

INLINE void write4(double *p, twoq z) {
#if STORE_HINT
    __asm__ volatile("stnp %q1, %q2, [%3]"
        : "=m"(*(double (*)[4])p) : "w"(z.a),"w"(z.b),"r"(p));
#else
    vst1q_f64(p,z.a);
    vst1q_f64(p+2,z.b);
#endif
}

INLINE twoq eval4(int op,const double *x,const double *y,size_t i,double s) {
    twoq a=read4(x+i);
    if (op==K_SCALE) {
        a.a=vmulq_n_f64(a.a,s);
        a.b=vmulq_n_f64(a.b,s);
    } else if (op==K_ADD || op==K_TRIAD) {
        twoq b=read4(y+i);
        if (op==K_ADD) {
            a.a=vaddq_f64(a.a,b.a);
            a.b=vaddq_f64(a.b,b.b);
        } else {
            a.a=vfmaq_n_f64(a.a,b.a,s);
            a.b=vfmaq_n_f64(a.b,b.b,s);
        }
    }
    return a;
}

INLINE double eval1(int op,const double *x,const double *y,size_t i,double s) {
    if (op==K_SCALE) return x[i]*s;
    if (op==K_ADD) return x[i]+y[i];
    if (op==K_TRIAD) return __builtin_fma(y[i],s,x[i]);
    return x[i];
}

INLINE void stream_segment(int op,double *restrict dst,const double *restrict x,
                           const double *restrict y,size_t lo,size_t hi,double s) {
    size_t i=lo;
    for (;i<hi && ((uintptr_t)(dst+i)&127);++i) dst[i]=eval1(op,x,y,i,s);
    for (;hi-i>=16;i+=16) {
        twoq a=eval4(op,x,y,i,s), b=eval4(op,x,y,i+4,s);
        twoq c=eval4(op,x,y,i+8,s), d=eval4(op,x,y,i+12,s);
        write4(dst+i,a);
        write4(dst+i+4,b);
        write4(dst+i+8,c);
        write4(dst+i+12,d);
    }
    for (;i<hi;++i) dst[i]=eval1(op,x,y,i,s);
}
#undef INLINE
