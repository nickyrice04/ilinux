// J716c Flash-Decoding single-token sparse attention for MLX-Omarchy Vulkan backend.
// Consumes compact selected positions from eye_span.pick(..., True) directly over BF16 K/V.
#include <nanobind/nanobind.h>
#include "mlx/primitives.h"
#include "mlx/allocator.h"
#include "mlx/backend/omarchy/encoder.h"
#include <array>
#include <bit>
#include <cstdint>
#include <span>
#include <stdexcept>
#include <utility>

namespace mx = mlx::core;
namespace vk = mlx::core::omarchy;
using mx::array;
using V = std::vector<array>;

static constexpr int kSplits = 16;

static void check(bool ok, const char* what) {
    if (!ok) throw std::invalid_argument(what);
}

static uint32_t word_off(const array& a, VkDeviceSize limit) {
    check(a.flags().row_contiguous && a.offset() >= 0 && a.offset() % 16 == 0 && a.nbytes() % 4 == 0,
          "aligned row-major buffer required");
    auto view = vk::binding(a);
    uint64_t off = uint64_t(a.offset());
    check(off <= view.range && a.nbytes() <= view.range - off && view.range <= limit &&
          off / 4 + a.nbytes() / 4 < (1u << 30), "Vulkan descriptor range");
    return uint32_t(off / 4);
}

struct Kernel { const char* name; std::span<const uint32_t> code; };
static Kernel get_kernel(int pass) {
#include "sparse_decode.h"
    throw std::invalid_argument("invalid pass");
}

class SparseDecode final : public mx::UnaryPrimitive {
    int pass;
    uint32_t k_sel;
    uint32_t m_total;
public:
    SparseDecode(mx::Stream s, int p, uint32_t ks, uint32_t mt)
        : mx::UnaryPrimitive(s), pass(p), k_sel(ks), m_total(mt) {}
    const char* name() const override { return pass == 0 ? "NeonSparseDecPart" : "NeonSparseDecMerge"; }
    bool is_equivalent(const mx::Primitive& b) const override {
        auto* o = dynamic_cast<const SparseDecode*>(&b);
        return o && o->pass == pass && o->k_sel == k_sel && o->m_total == m_total;
    }
    void eval_cpu(const V&, array&) override { throw std::invalid_argument("GPU required"); }
    void eval_gpu(const V& v, array& out) override {
        static_assert(std::endian::native == std::endian::little);
        auto& enc = vk::get_command_encoder(stream());
        const auto& c = enc.device().hardware_capabilities();
        check(c.device_name.find("G17C") != std::string::npos && c.subgroup_size == 32 &&
              (c.subgroup_operations & VK_SUBGROUP_FEATURE_ARITHMETIC_BIT) &&
              c.max_compute_work_group_invocations >= 128 && c.max_compute_work_group_size[0] >= 128,
              "G17C subgroup32 required");

        out.set_data(mx::allocator::malloc(out.nbytes()));
        vk::ComputeParams p{};
        static_assert(offsetof(vk::ComputeParams, output_size) == 20);
        auto maxr = c.max_storage_buffer_range;
        p.count = k_sel;
        p.operation = m_total;

        std::vector<vk::ComputeBinding> bindings;
        for (const auto& a : v) {
            enc.add_temporary(a);
            bindings.push_back(vk::binding(a));
        }
        enc.add_temporary(out);
        bindings.push_back(vk::binding(out));

        auto h = get_kernel(pass);
        if (pass == 0) {
            check(v.size() == 4, "part expects Q, K, V, pos");
            check(v[3].offset() == 0 && v[3].flags().row_contiguous, "pos buffer must be zero-offset contiguous");
            p.lhs_size = word_off(v[0], maxr);
            p.rhs_size = word_off(v[1], maxr);
            p.reduce_size = word_off(v[2], maxr);
            p.output_size = word_off(out, maxr);
            enc.dispatch_compute(h.name, h.code, bindings, p, uint32_t(kSplits), 2u, 1u);
        } else {
            check(v.size() == 1, "merge expects partial buffer");
            p.lhs_size = word_off(v[0], maxr);
            p.output_size = word_off(out, maxr);
            enc.dispatch_compute(h.name, h.code, bindings, p, 16u, 1u, 1u);
        }
    }
};

static array sparse_attend_decode(const array& q, const array& k, const array& v, const array& pos) {
    check(mx::default_device() == mx::Device::gpu, "GPU stream required");
    check(q.ndim() == 4 && k.ndim() == 4 && v.ndim() == 4 && pos.ndim() == 1, "tensor ranks");
    check(q.shape() == mx::Shape{1, 16, 1, 256} && q.dtype() == mx::bfloat16, "Q shape/dtype");
    int m = k.shape(2);
    check(m > 2048 && m <= 32768 && k.shape() == mx::Shape{1, 2, m, 256} && v.shape() == k.shape() &&
          k.dtype() == mx::bfloat16 && v.dtype() == mx::bfloat16, "K/V shape/dtype");
    int ks = pos.shape(0);
    check(ks >= 1 && ks <= 2052 && pos.dtype() == mx::int32, "positions shape/dtype");

    auto st = mx::default_stream(mx::Device::gpu);
    auto p0 = std::make_shared<SparseDecode>(st, 0, uint32_t(ks), uint32_t(m));
    array partial({16, kSplits, 258}, mx::float32, std::move(p0), V{q, k, v, pos});
    auto p1 = std::make_shared<SparseDecode>(st, 1, uint32_t(ks), uint32_t(m));
    return array({1, 16, 1, 256}, mx::bfloat16, std::move(p1), V{partial});
}

NB_MODULE(neon_sparse_decode, m) {
    m.def("attend_decode", &sparse_attend_decode,
          "Single-token Flash-Decoding sparse attention over compact selected key positions");
}
