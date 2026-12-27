#include "greedy.h"
#include <cassert>
#include <cstring>
#include <cstdio>
#include <vector>
#include <random>
#include <sys/mman.h>
#include <unistd.h>

int oracle(const float *s, int n) {
    if (n<=0 || !s) return -1;
    int best=0;
    for (int i=0;i<n;i++) {
        if (!std::isfinite(s[i])) return -1;
        if (s[i]>s[best]) best=i;
    }
    return best;
}
int main() {
    using eyelinux::select_token;
    int cases=0;
    auto test=[&](const float *p,int n) {
        const int got=select_token(p,n);
        assert(got==oracle(p,n));
        ++cases;
    };
    std::mt19937 rng(10880);
    test(nullptr,0); test(nullptr,1);
    std::vector<float> v(200004);
    test(v.data(),-1);
    for (int n=1;n<=130;n++) {
        for (int i=0;i<n;i++) {
            std::fill(v.begin(),v.begin()+n,-1.f);
            v[i]=1; test(v.data(),n);
            v[n-1-i]=1; test(v.data(),n);
            for (auto t:{0x7fc13200U,0xff823411U,0x7f800000U,0xff800000U,0x80000000U,0x00000000U,
                         0x00000001U,0x80000001U,0x7f7fffffU,0xff7fffffU}) {
                std::memcpy(v.data()+i,&t,4);test(v.data(),n);
            }
        }
    }
    for (int n:{1,8,15,16,17,32,511,128256,128257,200000}) {
        for (float x:{-0.0f,0.0f,-1.0f,std::numeric_limits<float>::lowest()}) {
            std::fill_n(v.begin(),n,x);test(v.data(),n);
            v[n/2]=-x;test(v.data(),n);
        }
        for (int k=0;k<20;k++) {
            for(int i=0;i<n+4;i++)v[i]=float(int(rng()%256)-128);
            test(v.data()+k%4,n);
        }
    }
    // Guard the byte after the last value, including all possible vector tails.
    long pg=sysconf(_SC_PAGESIZE);
    char *p=(char*)mmap(nullptr,pg*2,PROT_READ|PROT_WRITE,MAP_ANONYMOUS|MAP_PRIVATE,-1,0);
    assert(p!=MAP_FAILED && mprotect(p+pg,pg,PROT_NONE)==0);
    for(int n=1;n<160;n++) {
        float *end=(float*)(p+pg);
        std::fill_n(end-n,n,-5.f); end[-1]=5.f;
        test(end-n,n);
    }
    munmap(p,pg*2);
    std::printf("Validated %d arrays against the scalar oracle.\n",cases);
}
