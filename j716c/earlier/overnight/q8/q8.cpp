// Single-output MLX custom primitive. Fixed layouts, no device or driver changes.
// This module is for the pinned MLX Omarchy wheel and Apple G17C only.
#include <nanobind/nanobind.h>
#include "mlx/primitives.h"
#include "mlx/allocator.h"
#include "mlx/backend/omarchy/encoder.h"
#include <array>
#include <cstdint>
#include <stdexcept>
#include <span>
#include <string>
#include <limits>
#include <utility>

namespace nb=nanobind;
namespace mx=mlx::core;
namespace vk=mlx::core::omarchy;
using mx::array;
using Args=std::vector<array>;

static void check(bool ok,const char* explanation){
    if(!ok) throw std::invalid_argument(explanation);
}

struct Program{const char* key;std::span<const uint32_t> words;};
static Program select_shader(int K,int kind,int rows){
#include "bytecode.h"
    throw std::invalid_argument("untested program shape");
}

static mx::Shape geometry(const Args& v){
    check(v.size()==5,"expected five input buffers");
    auto& x=v[0]; auto& w=v[1]; auto& s=v[2]; auto& b=v[3]; auto& ids=v[4];
    check(x.dtype()==mx::bfloat16 && w.dtype()==mx::uint32 && s.dtype()==mx::bfloat16 &&
          b.dtype()==mx::bfloat16 && ids.dtype()==mx::uint32,"wrong dtype");
    check(ids.ndim()==3 && ids.shape(0)==1 && ids.shape(1)>0 && ids.shape(1)<=512 &&
          ids.shape(2)==8 && x.ndim()==5 && w.ndim()==3,"wrong dimensions");
    const int count=ids.shape(1), K=x.shape(4), N=w.shape(1);
    check((K==2048 && (N==512 || N==1024)) || (K==512 && N==2048),"projection geometry");
    check(x.shape()==mx::Shape{1,count,K==512?8:1,1,K} && w.shape()==mx::Shape{256,N,K/4} &&
          s.shape()==mx::Shape{256,N,K/64} && b.shape()==s.shape(),"bad projection layout");
    return {1,count,8,1,N};
}

static uint32_t base(const array& t){
    check(t.flags().row_contiguous && t.offset()>=0,"must use dense rows");
    auto off=static_cast<uint64_t>(t.offset());
    auto bytes=t.itemsize();
    check(off%bytes==0 && off/bytes+t.size()<std::numeric_limits<uint32_t>::max(),"offset out of range");
    auto info=vk::binding(t);
    check(off<=info.range && t.nbytes()<=info.range-off,"buffer extent");
    return uint32_t(off/bytes);
}

class EyeQ8 final:public mx::UnaryPrimitive{
    int which,rows;
public:
    EyeQ8(mx::Stream stream,int method,int group):mx::UnaryPrimitive(stream),which(method),rows(group){}
    const char* name() const override{return "EyeQ8";}
    void eval_cpu(const Args&,array&) override{throw std::invalid_argument("Vulkan only");}
    void eval_gpu(const Args& v,array& y) override{
        check(geometry(v)==y.shape() && y.dtype()==mx::bfloat16,"output layout changed");
        auto& enc=vk::get_command_encoder(stream());
        const auto& caps=enc.device().hardware_capabilities();
        check(caps.device_name.find("G17C")!=std::string::npos &&
              caps.storage_buffer_16bit_access && caps.subgroup_size==32 &&
              (caps.subgroup_operations & VK_SUBGROUP_FEATURE_ARITHMETIC_BIT) &&
              caps.max_compute_work_group_invocations>=256 &&
              caps.max_compute_work_group_size[0]>=256,"unsupported device for this test");
        const int K=v[0].shape(4), N=y.shape(4);
        auto program=select_shader(K,which,rows);
        check(N%rows==0 && v[4].size()<=4096,"invalid dispatch range");
        y.set_data(mx::allocator::malloc(y.nbytes()));
        vk::ComputeParams params{};
        // These first seven push constants have the same offsets in experts.comp.
        params.count=N;params.operation=base(v[0]);params.lhs_size=base(v[1]);
        params.rhs_size=base(v[2]);params.reduce_size=base(v[3]);
        params.output_size=base(v[4]);params.lhs_offset=base(y);
        static_assert(offsetof(vk::ComputeParams,lhs_offset)==24);
        std::array<vk::ComputeBinding,6> bind;
        for(size_t j=0;j<v.size();++j){
            bind[j]=vk::binding(v[j]);
            enc.add_temporary(v[j]);
        }
        bind[5]=vk::binding(y);
        enc.add_temporary(y);
        enc.dispatch_compute(program.key,program.words,bind,params,uint32_t(N/rows),uint32_t(v[4].size()),1);
    }
};

static array gather(const array& x,const array& w,const array& s,const array& b,
                    const array& ids,int which,int rows){
    Args in{x,w,s,b,ids};
    auto shape=geometry(in);
    select_shader(x.shape(4),which,rows);
    check(mx::default_device()==mx::Device::gpu,"GPU stream required");
    auto op=std::make_shared<EyeQ8>(mx::default_stream(mx::Device::gpu),which,rows);
    return array(std::move(shape),mx::bfloat16,std::move(op),std::move(in));
}

NB_MODULE(eye_q8,m){m.def("gather",&gather);}
