// SPDX-License-Identifier: MIT
// A bounded, stateless MLX primitive for single-position batches of dense BF16 × affine Q8.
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
static void need(bool ok,const char* why){if(!ok)throw std::invalid_argument(why);}
struct Shader {const char *name;std::span<const uint32_t> code;};
static Shader pick(int batch,int rows,int size){
#include "bytecode.h"
    throw std::invalid_argument("unmeasured geometry");
}
static mx::Shape shape(const Args &v,int group,int rows,int size){
    need(v.size()==4 && (group==64||group==128),"affine group");
    auto &x=v[0],&w=v[1],&s=v[2],&b=v[3];
    need(x.dtype()==mx::bfloat16 && w.dtype()==mx::uint32 && s.dtype()==x.dtype() && b.dtype()==x.dtype(),
         "expected BF16 activations and packed codes");
    need(x.ndim()==3 && x.shape(1)==1 && x.shape(0)>=1 && x.shape(0)<=4 && w.ndim()==2,"single position only");
    int B=x.shape(0),K=x.shape(2),N=w.shape(0);
    pick(B,rows,size);
    need((K==256||K==2048||K==4096||K==8192) && N>0 && N<=248320 && N%(size/32*rows)==0 &&
         N/(size/32*rows)<=65535 && w.shape(1)==K/4 && s.shape()==mx::Shape{N,K/group} &&
         b.shape()==s.shape(),"invalid packed dimensions");
    return {B,1,N};
}
static uint32_t base(const array &v){
    need(v.flags().row_contiguous && v.offset()>=0,"dense array required");
    auto binding=vk::binding(v);
    size_t off=v.offset();
    need(off%v.itemsize()==0 && off<=binding.range && v.nbytes()<=binding.range-off &&
          v.size()+off/v.itemsize()<std::numeric_limits<uint32_t>::max(),"invalid tensor extent");
    return off/v.itemsize();
}
class Dense final:public mx::UnaryPrimitive {
    int group,rows,size;
public:
    Dense(mx::Stream stream,int g,int r,int t):mx::UnaryPrimitive(stream),group(g),rows(r),size(t){}
    const char* name() const override{return "EyelinuxDense";}
    void eval_cpu(const Args&,array&) override{throw std::invalid_argument("GPU only");}
    void eval_gpu(const Args &v,array &out) override{
        need(out.shape()==shape(v,group,rows,size) && out.dtype()==mx::bfloat16,"invalid output");
        auto &enc=vk::get_command_encoder(stream());
        auto &caps=enc.device().hardware_capabilities();
        need(caps.device_name.find("G17C")!=std::string::npos &&
             caps.storage_buffer_16bit_access && caps.subgroup_size==32 &&
             (caps.subgroup_operations&VK_SUBGROUP_FEATURE_ARITHMETIC_BIT) &&
             caps.max_compute_work_group_invocations>=unsigned(size) &&
             caps.max_compute_work_group_size[0]>=unsigned(size),"unsupported device");
        auto shader=pick(out.shape(0),rows,size);
        out.set_data(mx::allocator::malloc(out.nbytes()));
        vk::ComputeParams p{};
        p.count=out.shape(2);p.operation=base(v[0]);p.lhs_size=base(v[1]);p.rhs_size=base(v[2]);
        p.reduce_size=base(v[3]);p.output_size=base(out);p.lhs_offset=v[0].shape(2);p.rhs_offset=group;
        static_assert(offsetof(vk::ComputeParams,rhs_offset)==28);
        std::array<vk::ComputeBinding,5> buffers;
        for(size_t i=0;i<4;i++){buffers[i]=vk::binding(v[i]);enc.add_temporary(v[i]);}
        buffers[4]=vk::binding(out);enc.add_temporary(out);
        enc.dispatch_compute(shader.name,shader.code,buffers,p,p.count/(size/32*rows),1u,1u);
    }
};
static array dense(const array &x,const array &w,const array &s,const array &b,int g,int r,int t){
    Args v{x,w,s,b};
    auto dims=shape(v,g,r,t);
    need(mx::default_device()==mx::Device::gpu,"GPU required");
    auto fn=std::make_shared<Dense>(mx::default_stream(mx::Device::gpu),g,r,t);
    return array(std::move(dims),mx::bfloat16,std::move(fn),std::move(v));
}
NB_MODULE(eye_dense,m){m.def("dense",&dense);}
