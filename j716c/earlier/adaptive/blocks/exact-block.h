// SPDX-License-Identifier: MIT
// From benchmarks/match/pace.c
__attribute__((noinline))
static uint32_t block(uint32_t seed, unsigned n) {
    _Alignas(64) uint32_t data[ROW];
    for (unsigned i=0; i<n; ++i) data[i]=seed+0x7f4a7c15u*i;
    for (uint32_t j=1; j<=ROUNDS; ++j) {
        for (unsigned i=0; i<n; ++i) {
            uint32_t x=data[i];
            x=(x^(x>>16))*0x7feb352du;
            x=(x^(x>>15))*0x846ca68bu;
            data[i]=x+j;
        }
    }
    uint32_t result=0;
    for (unsigned i=0; i<n; ++i) result+=data[i];
    return result;
}
