// Compare two consecutive short, deterministic replies after ordinary pauses.
// Reuse the unmodified reference's model setup, template, scanner and checks.
#include <fstream>
#include <thread>
#define main fixture_entry_point
#include "prefix.cpp"
#undef main

namespace {
constexpr int short_tokens=64;
struct Reply {
    int64_t start, submit_return, available, first, end;
    long long reads;
    std::array<llama_token,2> selected;
};
long long storage_bytes() {
    std::ifstream f("/proc/self/io");
    std::string name; long long value;
    while (f>>name>>value) if(name=="read_bytes:") return value;
    throw std::runtime_error("read counter unavailable");
}
Reply reply(Engine &e,const Prompts &prompt) {
    Reply r{};
    auto before=storage_bytes();
    r.start=now_ns();
    llama_memory_clear(e.mem,false);
    e.eval(prompt.data(),short_tokens,0);
    r.submit_return=now_ns();
    llama_synchronize(e.ctx.get());
    r.available=now_ns();
    r.selected[0]=e.greedy();
    r.first=now_ns();
    e.eval(&r.selected[0],1,short_tokens);
    r.selected[1]=e.greedy();
    e.check_positions(short_tokens);
    r.end=now_ns();
    r.reads=storage_bytes()-before;
    require(before>=0 && r.reads>=0,"invalid read counter");
    return r;
}
void print_reply(const Reply& r) {
    cout<<"{\"start\":"<<r.start<<",\"eval_return\":"<<r.submit_return
        <<",\"sync_return\":"<<r.available<<",\"first\":"<<r.first
        <<",\"end\":"<<r.end<<",\"reads\":"<<r.reads<<"}";
}
}
int main(int argc,char** argv) {
    try {
        require(argc==2,"only the generated 1B fixture");
        require(llama_build_number()==10280 && safe_version(llama_commit()).substr(0,9)=="61881b1f7","wrong build");
        check_fixture(argv[1]);
        const auto in=make_prompts();
        llama_log_set(capture,nullptr);ggml_log_set(capture,nullptr);
        ggml_backend_load_all();llama_backend_init();
        struct Cleanup{~Cleanup(){llama_backend_free();}} cleanup;
        Engine engine(argv[1]);
        const auto ref=reply(engine,in);
        cout<<"{\"event\":\"setup\",\"positions\":"<<short_tokens<<",\"offloaded\":17,\"selected\":["
            <<ref.selected[0]<<","<<ref.selected[1]<<"]}"<<endl;
        const int pauses[]={0,250,1000,5000},order[]={0,1,3,2};
        for (int rep=0;rep<8;++rep) {
            std::this_thread::sleep_for(std::chrono::seconds(8));
            Reply prev=reply(engine,in);
            require(prev.selected==ref.selected,"initial reply changed");
            for (int j=0;j<4;++j){
                const int k=rep<4?rep:7-rep;
                const int gap=pauses[(k+order[rep<4?j:3-j])%4];
                if(gap)std::this_thread::sleep_for(std::chrono::milliseconds(gap));
                auto a=reply(engine,in);
                auto b=reply(engine,in);
                require(a.selected==ref.selected && b.selected==ref.selected,"reply changed");
                cout<<"{\"event\":\"pair\",\"block\":"<<rep<<",\"gap\":"<<gap<<",\"prior_end\":"<<prev.end<<",\"a\":";
                print_reply(a);cout<<",\"b\":";print_reply(b);cout<<"}"<<endl;
                prev=b;
            }
        }
        cout<<"{\"event\":\"complete\",\"pairs\":32,\"ids\":128}"<<endl;
        return 0;
    } catch (const std::exception &e) {
        std::cerr<<"Pause check failed: "<<e.what()<<std::endl;
        return 1;
    }
}
