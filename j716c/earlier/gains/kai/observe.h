// Observe a private CPU backend on generated inputs, never a user model or prompt.
#include <dlfcn.h>
#include <filesystem>
#include "ggml-cpu.h"
namespace lab {
static std::atomic<bool> pack(false), d3(false), off(false),warn(false);
static std::atomic<int> q4(0);
static void note(const char *text) {
    if(!text)return;
    if(std::strstr(text,"CPU_KLEIDIAI") && std::strstr(text,"model buffer size"))pack=true;
    if(std::strstr(text,"kleidiai: SME2 enabled (runtime-detected SME cores=3)"))d3=true;
    if(std::strstr(text,"kleidiai: SME disabled"))off=true;
    if(std::strstr(text,"kleidiai: primary q4 kernel feature")){
        if(std::strstr(text,"SME2"))q4=4;
        else if(std::strstr(text,"SME"))q4=3;
        else if(std::strstr(text,"I8MM"))q4=2;
        else q4=1;
    }
    if(std::strstr(text,"kleidiai: no runtime kernel slot"))warn=true;
}
static bool proof(const char *s) {return s && s[0] && s[1]==0 && (s[0]=='w'||s[0]=='r');}
struct Oracle {
    FILE *fp=nullptr;
    char op='-';
    int n=0,same=0;
    double min_cos=1, peak=0, max_ratio=0;
    uint32_t state=1234567;
    void start() {
        Dl_info info{};
        const char *path=std::getenv("LAB_MODULE");
        if(!path || !dladdr(reinterpret_cast<void*>(&ggml_cpu_has_sme2),&info) ||
              !std::filesystem::equivalent(path,info.dli_fname))std::exit(64);
        if(ggml_cpu_has_sve())std::exit(65);
        const char *mode=std::getenv("LAB_PROOF_MODE");
        if(!mode)return;
        if(!std::strcmp(mode,"f")){op='f';return;}
        const char *name=std::getenv("LAB_ORACLE");
        if(!name || !proof(mode))std::exit(66);
        op=mode[0];
        fp=std::fopen(name,op=='w'?"wbx":"rb");
        if(!fp)std::exit(67);
    }
    void check(const float *x,int count,int &next) {
        if(op=='-')return;
        if(op=='w') {
            if(std::fwrite(x,sizeof(float),count,fp)!=size_t(count))std::exit(68);
            same++;
        } else if(op=='r') {
            std::vector<float> y(count);
            if(std::fread(y.data(),sizeof(float),count,fp)!=size_t(count))std::exit(69);
            int top=0;
            double dot=0,dx=0,dy=0,err=0;
            for(int i=0;i<count;i++){
                if(!std::isfinite(y[i]))std::exit(70);
                if(y[i]>y[top])top=i;
                const double a=x[i],b=y[i];
                dot+=a*b; dx+=a*a; dy+=b*b; err+=(a-b)*(a-b);
                peak=std::max(peak,std::abs(a-b));
            }
            if(dx<=0 || dy<=0)std::exit(71);
            min_cos=std::min(min_cos,dot/std::sqrt(dx*dy));
            max_ratio=std::max(max_ratio,std::sqrt(err/dy));
            same+=top==next;
        }
        n++;
        // Keep the next input identical even if two prediction scores swap order.
        state=1664525u*state+1013904223u;
        next=int(259+state%(count-259));
    }
    void finish(){
        if(fp) {
            if(op=='r'&&std::fgetc(fp)!=EOF)std::exit(72);
            if(std::ferror(fp)||std::fclose(fp)!=0)std::exit(73);
        }
        std::printf("{\"module\":true,\"sme2\":%d,\"packed\":%d,\"d3\":%d,\"off\":%d,"
                    "\"q4\":%d,\"warn\":%d,\"proof\":\"%c\",\"positions\":%d,\"same\":%d,"
                    "\"min_cos\":%.14g,\"max_relative_l2\":%.14g,\"max_abs\":%.14g}\n",
                    ggml_cpu_has_sme2(),int(pack.load()),int(d3.load()),int(off.load()),q4.load(),
                    int(warn.load()),op,n,same,min_cos,max_ratio,peak);
    }
};
}
