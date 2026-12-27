// SPDX-License-Identifier: MIT
// Snapshots of this process only. No counter is sampled in a timed token.
#include <dirent.h>
#include <fstream>
#include <sstream>
#include <map>
#include <array>
using Row=std::array<uint64_t,9>;
using Snapshot=std::map<std::string,Row>;
static constexpr const char *fields[]={"se.nr_migrations","nr_voluntary_switches",
    "nr_involuntary_switches","uclamp.max","se.slice","nr_switches"};
static Snapshot sample_workers() {
    Snapshot result;
    auto *directory=opendir("/proc/self/task");
    need(directory!=nullptr,"task list");
    while(auto *item=readdir(directory)) {
        if(item->d_name[0]=='.')continue;
        auto folder=std::string("/proc/self/task/")+item->d_name+"/";
        std::ifstream stats(folder+"schedstat"),sched(folder+"sched");
        Row row{};
        need(bool(stats >> row[0] >> row[1] >> row[2]),"run queue");
        std::string line;
        unsigned found=0;
        while(std::getline(sched,line)){
            std::istringstream lines(line);
            std::string k,sep;
            if(!(lines>>k>>sep)||sep!=":")continue;
            for(size_t n=0;n<std::size(fields);n++){
                if(k!=fields[n])continue;
                need(bool(lines>>row[3+n]),"task field");
                found++;
            }
        }
        need(found==std::size(fields) && result.emplace(item->d_name,row).second,"task counters");
    }
    need(closedir(directory)==0 && !result.empty(),"task read");
    return result;
}
static void dump_workers(const Snapshot& a,const Snapshot& z) {
    need(a.size()==z.size(),"worker set changed");
    std::printf("],\"tasks\":[");
    int n=0;
    for(const auto &entry:a) {
        need(z.count(entry.first)==1,"worker exited");
        auto &stop=z.at(entry.first);
        std::printf("%s[",n++?",":"");
        for(int i=0;i<9;i++){
            bool level=i==6||i==7;
            auto start=entry.second[i];
            need(level?stop[i]==start:stop[i]>=start,"counter change");
            std::printf("%s%" PRIu64,i?",":"",level?start:stop[i]-start);
        }
        std::printf("]");
    }
}
