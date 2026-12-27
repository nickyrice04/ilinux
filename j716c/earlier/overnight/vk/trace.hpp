// Disposable, per-process counters. Never collect text, GPU addresses or file names.
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <ctime>
namespace {
struct lab_counters {
    using counter = std::atomic<unsigned long long>;
    counter graphs{}, nodes{}, dispatch{}, submits{}, commands{}, sync{}, waits{}, with_early{},
            nonempty{}, attached{}, empty_fences{}, transfer{}, polls{}, sleep_ns{}, poll_ns{},
            submit_ns{}, graph_ns{}, record_ns{}, cmd_batches{};
    ~lab_counters() {
        std::fprintf(stderr, "LAB {");
#define FIELD(x) std::fprintf(stderr, "\"" #x "\":%llu,", x.load())
        FIELD(graphs); FIELD(nodes); FIELD(dispatch); FIELD(submits); FIELD(commands);
        FIELD(sync); FIELD(waits); FIELD(with_early); FIELD(nonempty); FIELD(attached);
        FIELD(empty_fences); FIELD(transfer); FIELD(polls); FIELD(sleep_ns); FIELD(poll_ns);
        FIELD(submit_ns); FIELD(graph_ns); FIELD(record_ns);
#undef FIELD
        std::fprintf(stderr, "\"cmd_batches\":%llu}\n",cmd_batches.load());
    }
} lab;
static inline uint64_t lab_clock() {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return uint64_t(t.tv_sec)*1000000000ULL+t.tv_nsec;
}
struct lab_span {
    lab_counters::counter& counter;
    uint64_t start=lab_clock();
    ~lab_span(){counter.fetch_add(lab_clock()-start,std::memory_order_relaxed);}
};
}
