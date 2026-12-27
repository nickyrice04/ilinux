// SPDX-License-Identifier: MIT
// FP32 row-major dense A @ B. Includes packing and full result stores.
#include <arm_sme.h>
#include <stddef.h>
#include <stdint.h>
#include <sys/auxv.h>
#include <asm/hwcap.h>

int available(void) {
#ifdef HWCAP2_SME_F32F32
    const unsigned long h=getauxval(AT_HWCAP2);
    return (h & HWCAP2_SME) && (h & HWCAP2_SME_F32F32);
#else
    return 0;
#endif
}
__arm_locally_streaming __arm_new("za")
int product(const float *restrict a, const float *restrict b, float *restrict c,
            unsigned m,unsigned n,unsigned k,float *restrict temp,int packed) {
    if(svcntw()!=16 || !m || !n || !k || m>8192 || n>8192 || k>8192 ||
       (m%32) || (n%32) || (k%16)) return -1;
    svbool_t pg=svptrue_b32();
    float *pa=temp, *pb=temp+(size_t)m*k;
    // Two ZA tiles transpose a 32 by 16 strip of A and store K by 32 panels.
    for (unsigned i=0; i<m; i+=32) {
        for (unsigned z=0; z<k; z+=16){
            for (unsigned r=0;r<16;r++){
                svld1_hor_za32(0,r,pg,a+(i+r)*k+z);
                svld1_hor_za32(1,r,pg,a+(i+16+r)*k+z);
            }
            for (unsigned r=0;r<16;r++){
                svst1_ver_za32(0,r,pg,pa+i*k+(z+r)*32);
                svst1_ver_za32(1,r,pg,pa+i*k+(z+r)*32+16);
            }
        }
    }
    if (packed) {
        for (unsigned j=0;j<n;j+=32) {
            for(unsigned z=0;z<k;z++){
                svst1_f32(pg,pb+j*k+z*32,svld1_f32(pg,b+z*n+j));
                svst1_f32(pg,pb+j*k+z*32+16,svld1_f32(pg,b+z*n+j+16));
            }
        }
    }
    for (unsigned i=0;i<m;i+=32) {
        for (unsigned j=0;j<n;j+=32) {
            const float *ra=pa+i*k, *rb=packed ? pb+j*k : b+j;
            unsigned stride=packed?32:n;
            svzero_za();
            for (unsigned z=0;z<k;z++){
                svfloat32_t a0=svld1_f32(pg,ra);
                svfloat32_t a1=svld1_f32(pg,ra+16);
                svfloat32_t b0=svld1_f32(pg,rb+z*stride);
                svfloat32_t b1=svld1_f32(pg,rb+z*stride+16);
                svmopa_za32_f32_m(0,pg,pg,a0,b0);
                svmopa_za32_f32_m(1,pg,pg,a0,b1);
                svmopa_za32_f32_m(2,pg,pg,a1,b0);
                svmopa_za32_f32_m(3,pg,pg,a1,b1);
                ra+=32;
            }
            for(unsigned r=0;r<16;r++){
                svst1_hor_za32(0,r,pg,c+(i+r)*n+j);
                svst1_hor_za32(1,r,pg,c+(i+r)*n+j+16);
                svst1_hor_za32(2,r,pg,c+(i+r+16)*n+j);
                svst1_hor_za32(3,r,pg,c+(i+r+16)*n+j+16);
            }
        }
    }
    return 0;
}
