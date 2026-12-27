/* Diagnostic only. Each worker measures its own user code. No counter sampling. */
#include <linux/perf_event.h>
#include <sys/syscall.h>
#include <sys/ioctl.h>
#include <sys/resource.h>
#include <inttypes.h>
struct trace {
    int cycles, instructions;
    uint64_t reading[5], cpu_ns;
    long moved, cs;
    double checksum;
};
static void checked(int good,const char *what){
    if(!good){perror(what);_exit(65);}
}
static int setup_event(uint64_t id,int leader){
    struct perf_event_attr x={.type=PERF_TYPE_HARDWARE, .size=sizeof x, .config=id,
        .read_format=PERF_FORMAT_GROUP|PERF_FORMAT_TOTAL_TIME_ENABLED|PERF_FORMAT_TOTAL_TIME_RUNNING,
        .disabled=(leader<0), .exclude_kernel=1,.exclude_hv=1};
    int fd=syscall(SYS_perf_event_open,&x,0,-1,leader,PERF_FLAG_FD_CLOEXEC);
    checked(fd>=0, "perf event");
    return fd;
}
static long migrations(void){
    char line[256]; long n=-1;
    FILE *f=fopen("/proc/thread-self/sched","r");
    checked(f!=NULL,"own sched");
    while(fgets(line,sizeof line,f))if(sscanf(line,"se.nr_migrations : %ld",&n)==1)break;
    fclose(f);
    checked(n>=0,"migrations");
    return n;
}
static long switches(void){
    struct rusage r;
    checked(!getrusage(RUSAGE_THREAD,&r),"thread times");
    return r.ru_nvcsw+r.ru_nivcsw;
}
static uint64_t thread_ns(void){
    struct timespec t;
    checked(!clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t),"clock");
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
static void measure_setup(struct trace *m){
    m->cycles=setup_event(PERF_COUNT_HW_CPU_CYCLES,-1);
    m->instructions=setup_event(PERF_COUNT_HW_INSTRUCTIONS,m->cycles);
}
static void measure_start(struct trace *m){
    m->moved=migrations();
    m->cs=switches();
    checked(!ioctl(m->cycles,PERF_EVENT_IOC_ENABLE,PERF_IOC_FLAG_GROUP),"counter start");
    m->cpu_ns=thread_ns();
}
static void measure_stop(struct trace *m){
    m->cpu_ns=thread_ns()-m->cpu_ns;
    checked(!ioctl(m->cycles,PERF_EVENT_IOC_DISABLE,PERF_IOC_FLAG_GROUP),"counter stop");
    m->cs=switches()-m->cs;
    m->moved=migrations()-m->moved;
    checked(read(m->cycles,m->reading,sizeof m->reading)==(ssize_t)sizeof m->reading
            && m->reading[0]==2,"counter read");
    close(m->instructions);
    close(m->cycles);
}
static void print_trace(struct trace *m,double begin,double end,int b,int e,uint64_t iters){
    printf("{\"trace\":1,\"start\":%.9f,\"end\":%.9f,\"first\":%d,\"last\":%d,"
           "\"iterations\":%"PRIu64",\"ns\":%"PRIu64",\"enabled\":%"PRIu64",\"running\":%"PRIu64","
           "\"cycles\":%"PRIu64",\"instructions\":%"PRIu64",\"migrations\":%ld,\"cs\":%ld,"
           "\"checksum\":%.16g}\n",begin,end,b,e,iters,m->cpu_ns,m->reading[1],
           m->reading[2],m->reading[3],m->reading[4],m->moved,m->cs,m->checksum);
}
