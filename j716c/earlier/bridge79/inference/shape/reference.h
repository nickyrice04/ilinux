/* No model or user data.
 * Q4_K layout follows ggml-common.h and ggml-quants.c in the local
 * llama.cpp d0a75b311e636c2aee571ba7ef0b555a60370523 tree.
 * Compute the expected dot products from the logical values *before* packing.
 */
enum { QS_ROWS = 37, QS_STRIDE = 176, QS_WORDS = QS_ROWS * QS_STRIDE };

/* Same input pattern as the original vkqual software control. */
static uint32_t mixu(uint32_t x)
{
    x ^= x >> 16;
    x *= 0x7feb352du;
    x ^= x >> 15;
    x *= 0x846ca68bu;
    return x ^ (x >> 16);
}

static uint32_t qs_random(unsigned row, unsigned i, unsigned stream)
{
    return mixu(row * 0x9e3779b9u + i * 0xd1b54a35u + stream * 0x7654321u);
}

static int qs_input(unsigned row, unsigned i)
{
    return (int)(qs_random(row, i, 7) % 9u) - 4;
}

static int qs_scale(unsigned w, unsigned g) { return 1 + qs_random(w, g, 8) % 4; }
static int qs_bias(unsigned w, unsigned g) { return (int)(qs_random(w, g, 9) & 255u) - 160; }

static void qs_make(uint32_t *p, unsigned row)
{
    unsigned w = (row * 13u + 5u) % QS_ROWS;
    int sums[4] = {0};
    memset(p, 0, 168*sizeof(*p));
    uint8_t *s = (uint8_t *)(p+1);
    uint8_t *q4 = (uint8_t *)(p+4);
    uint8_t *q8 = (uint8_t *)(p+40);
    uint8_t *x = (uint8_t *)(p+104);
    p[0] = 0x34003000u; /* FP16 d = 1/8 and dmin = 1/4 */
    for (unsigned g=0; g<4; ++g) {
        _Float16 half[2] = {qs_scale(w,g)/16.0f, qs_bias(w,g)/16.0f};
        memcpy(p+36+g, half, 4);
    }
    for (unsigned g=0; g<8; ++g) {
        int a = qs_random(w,g,1) & 63;
        int m = qs_random(w,g,2) & 63;
        if (g<4) {
            s[g] = a;
            s[4+g] = m;
        } else {
            s[g-4] |= (a >> 4) << 6;
            s[g] |= (m >> 4) << 6;
            s[g+4] = (a & 15) | ((m & 15) << 4);
        }
        for (unsigned j=0; j<32; ++j) {
            unsigned i = g*32+j;
            int v = qs_input(row,i);
            int nibble = qs_random(w,i,3) & 15;
            int byte = qs_random(w,i,4) & 255;
            x[i] = (uint8_t)v;
            q8[i] = (uint8_t)byte;
            q4[(g/2)*32+j] |= nibble << (g%2 ? 4 : 0);
            sums[0] += v*(2*a*nibble - 4*m);
            sums[1] += v*(qs_scale(w,i/64)*byte + qs_bias(w,i/64));
            sums[2] += v*(qs_scale(w,i/128)*byte + qs_bias(w,i/128));
            sums[3] += v*16;
        }
    }
    for (unsigned j=0; j<4; ++j) {
        float value = sums[j] / 16.0f;
        memcpy(p+168+j, &value, 4);
    }
}
