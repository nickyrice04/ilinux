// Deterministic first maximum of a finite FP32 score array. A negative result
// rejects invalid input. Check every element, including the losing candidates.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>
#if defined(__aarch64__)
#include <arm_neon.h>
#endif
#ifdef __FAST_MATH__
#error "The greedy selector requires finite checks and IEEE comparisons"
#endif

namespace eyelinux {
inline int select_token(const float *scores, int n) noexcept {
    if (!scores || n <= 0) return -1;
    int i = 0;
    float maximum = std::numeric_limits<float>::lowest();
#if defined(__aarch64__)
    // Separate maxima shorten the dependency chain. Integer magnitude bits
    // catch either infinity and every NaN independently of FP min/max rules.
    const auto signless = vdupq_n_u32(0x7fffffffU);
    float32x4_t m[4];
    uint32x4_t mag[4];
    for (int k=0; k<4; ++k) {
        m[k] = vdupq_n_f32(maximum);
        mag[k] = vdupq_n_u32(0);
    }
    for (; i <= n-16; i+=16) {
        for (int k=0; k<4; ++k) {
            const auto f = vld1q_f32(scores+i+4*k);
            m[k] = vmaxq_f32(m[k], f);
            mag[k] = vmaxq_u32(mag[k], vandq_u32(signless, vreinterpretq_u32_f32(f)));
        }
    }
    if (vmaxvq_u32(vmaxq_u32(vmaxq_u32(mag[0],mag[1]),vmaxq_u32(mag[2],mag[3]))) >= 0x7f800000U)
        return -1;
    maximum = vmaxvq_f32(vmaxq_f32(vmaxq_f32(m[0],m[1]),vmaxq_f32(m[2],m[3])));
#endif
    for (; i<n; ++i) {
        if (!std::isfinite(scores[i])) return -1;
        if (scores[i] > maximum) maximum = scores[i];
    }
    // Scan in order. A tie, including +0 and -0, goes to the smaller ID.
    int j = 0;
#if defined(__aarch64__)
    const auto best = vdupq_n_f32(maximum);
    for (; j <= n-16; j+=16) {
        const auto a = vceqq_f32(vld1q_f32(scores+j),best);
        const auto b = vceqq_f32(vld1q_f32(scores+j+4),best);
        const auto c = vceqq_f32(vld1q_f32(scores+j+8),best);
        const auto d = vceqq_f32(vld1q_f32(scores+j+12),best);
        if (vmaxvq_u32(vorrq_u32(vorrq_u32(a,b),vorrq_u32(c,d)))) break;
    }
#endif
    for (; j<n; ++j) if (scores[j] == maximum) return j;
    return -1;
}
}
