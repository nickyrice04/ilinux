/* Standalone, generated unsigned integer test for native and translated execution.
 * Compile with -O3 and one of the targets listed in vectors.py.
 * The reference calculation is in Python and independent of this executable.
 */
#include <stdint.h>
#include <stdio.h>
#include <inttypes.h>

enum { COUNT=8192 };
static volatile uint32_t seed;

__attribute__((noinline))
static uint32_t block(uint32_t x0, unsigned size, unsigned rounds) {
    _Alignas(64) uint32_t values[COUNT];
    for (unsigned i=0; i<size; i++) values[i]=x0+i*0x7f4a7c15u;
    for (unsigned j=1; j<=rounds; j++) {
        for (unsigned i=0; i<size; i++) {
            uint32_t x=values[i];
            x=(x^(x>>16))*0x7feb352du;
            x=(x^(x>>15))*0x846ca68bu;
            values[i]=x+j;
        }
    }
    uint32_t sum=0;
    for (unsigned i=0; i<size; i++) sum+=values[i];
    return sum;
}
int main(void) {
    const unsigned lengths[]={1,2,4,7,8,9,15,16,17,31,32,33,48,63,64,65,127,128,256,257,1024,4095,8192};
    const unsigned depth[]={0,1,2,5,16,32};
    for (unsigned k=0; k<8; k++) {
        seed=0x7b627939u+0x9e3779b9u*k;
        for (unsigned i=0; i<sizeof(lengths)/sizeof(*lengths); i++) {
            for (unsigned j=0; j<sizeof(depth)/sizeof(*depth); j++) {
                unsigned n=lengths[i],d=depth[j];
                printf("%u %u %u %" PRIu32 "\n",k,n,d,block(seed,n,d));
            }
        }
    }
    return fflush(stdout)!=0 || ferror(stdout);
}
