// SPDX-License-Identifier: MIT
// User-space, geometry-restricted 8-bit expert primitive. The Python caller
// supplies the matching input layout. There is no executable shader input.
#include <nanobind/nanobind.h>
#include "mlx/primitives.h"
#include "mlx/allocator.h"
#include "mlx/backend/omarchy/encoder.h"
#include <array>
#include <cstdint>
#include <limits>
#include <span>
#include <stdexcept>
#include <string>
namespace mx=mlx::core;
namespace vk=mlx::core::omarchy;
using mx::array;
using Args=std::vector<array>;
struct Shader {const char* name;std::span<const uint32_t> code;};
static Shader shader(int dim,int pack,int meta,int unroll) {
#include "bytecode.h"
    throw std::invalid_argument("unmeasured layout");
}
static void need(bool ok,const char* why) { if(!ok)throw std::invalid_argument(why); }
static mx::Shape shape(const Args &v) {
    need(v.size()==6,"six inputs expected");
    auto& x=v[0];auto& w=v[1];auto& s=v[2];auto& b=v[3];auto& ids=v[4];auto& order=v[5];
    need(x.ndim()==5 && ids.ndim()==3 && w.ndim()==3,"unsupported ranks");
    int dim=x.shape(4),n=w.shape(1),steps=ids.shape(1);
    need((dim==512 && n==2048)||(dim==2048 && n==512),"wrong expert size");
    need(x.dtype()==mx::bfloat16 && w.dtype()==mx::uint32 && s.dtype()==x.dtype() &&
         b.dtype()==s.dtype() && ids.dtype()==mx::uint32 && order.dtype()==ids.dtype(),"types");
    need(steps>0 && steps<=512 && ids.shape()==mx::Shape{1,steps,8} && ids.shape()==order.shape(),"indices");
    need(x.shape()==mx::Shape{1,steps,dim==512?8:1,1,dim} && w.shape()==mx::Shape{256,n,dim/4} &&
         s.shape()==mx::Shape{256,n,dim/64} && s.shape()==b.shape(),"bad extent");
    return {1,steps,8,1,n};
}
static uint32_t base(const array &v) {
    need(v.flags().row_contiguous && v.offset()>=0,"contiguous buffer required");
    auto b=vk::binding(v);
    size_t start=v.offset(),bytes=v.itemsize();
    need(start%bytes==0 && start<=b.range && v.nbytes()<=b.range-start &&
         start/bytes+v.size()<std::numeric_limits<uint32_t>::max(),"out of range");
    return uint32_t(start/bytes);
}
class Interleaved final:public mx::UnaryPrimitive {
    const int pack,meta,unroll;
    const bool sorted;
public:
    Interleaved(mx::Stream stream,int width,int coefficients,int steps,bool permuted):
        mx::UnaryPrimitive(stream),pack(width),meta(coefficients),unroll(steps),sorted(permuted){}
    const char *name()const override{return "EyeInterleavedQ8";}
    void eval_cpu(const Args&,array&)override{throw std::invalid_argument("GPU only");}
    void eval_gpu(const Args &v,array &out)override{
        need(out.shape()==shape(v) && out.dtype()==mx::bfloat16,"output shape");
        auto &enc=vk::get_command_encoder(stream());
        auto &c=enc.device().hardware_capabilities();
        need(c.device_name.find("G17C")!=std::string::npos && c.storage_buffer_16bit_access &&
             c.subgroup_size==32 && c.max_compute_work_group_invocations>=32 &&
             c.max_compute_work_group_size[0]>=32,"unqualified device");
        auto module=shader(v[0].shape(4),pack,meta,unroll);
        out.set_data(mx::allocator::malloc(out.nbytes()));
        vk::ComputeParams p{};
        p.count=out.shape(4);p.operation=base(v[0]);p.lhs_size=base(v[1]);p.rhs_size=base(v[2]);
        p.reduce_size=base(v[3]);p.output_size=base(v[4]);p.lhs_offset=base(out);
        p.rhs_offset=base(v[5]);p.output_offset=v[4].size();p.aux_size=sorted?1:0;
        static_assert(offsetof(vk::ComputeParams,aux_size)==36);
        std::array<vk::ComputeBinding,7> buffers;
        for(size_t i=0;i<v.size();++i){ buffers[i]=vk::binding(v[i]);enc.add_temporary(v[i]); }
        buffers[6]=vk::binding(out);enc.add_temporary(out);
        enc.dispatch_compute(module.name,module.code,buffers,p,p.count/32,p.output_offset,1u);
    }
};
static array gather(const array &x,const array &w,const array &s,const array &b,const array &ids,
                    const array &order,int pack,int meta,int unroll,bool sorted) {
    Args in{x,w,s,b,ids,order};
    auto dims=shape(in);
    shader(x.shape(4),pack,meta,unroll);
    need(mx::default_device()==mx::Device::gpu,"GPU only");
    auto fn=std::make_shared<Interleaved>(mx::default_stream(mx::Device::gpu),pack,meta,unroll,sorted);
    return array(std::move(dims),mx::bfloat16,std::move(fn),std::move(in));
}
NB_MODULE(eye_pack,m){m.def("gather",&gather);}
