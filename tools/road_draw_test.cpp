// SPDX-License-Identifier: GPL-2.0-or-later
#include "../gpu/shim/bbport_mesh_probe.h"
#include <cassert>
#include <string>
#include <filesystem>
using namespace BbMeshProbe;
static std::array<unsigned char,1024> data{};
static unsigned reads;
extern "C" int runtime_memory_read_backing(uintptr_t p,void* dst,uint64_t n) {
    ++reads;
    if(p>data.size() || n>data.size()-p) return 0;
    std::memcpy(dst,data.data()+p,n); return 1;
}
int main() {
    Config c;
    std::string list;
    for(int count:{30,33,36,39}) {
        if(!list.empty()) list+=';';
        list+="v1:16:12:3:"+std::to_string(count)+":3:"+
            std::string("010000000000000000000000020000000000000000000000030000000000000000000000:")+
            "000001000200"+std::string(84,'0');
    }
    assert(ParseRoad(list,c.roads));
    assert(!ParseRoad(list+";",c.roads));
    assert(!ParseRoad(list.substr(0,list.find(';')),c.roads));
    auto bad=list; bad[14]='9'; assert(!ParseRoad(bad,c.roads));
    const auto file=std::filesystem::temp_directory_path()/
        ("dc-road-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
#ifdef _WIN32
    _putenv_s("BB_ROAD_DRAW",list.c_str());
    _putenv_s("BB_MESH_PROBE_TRIGGER",file.string().c_str());
#else
    setenv("BB_ROAD_DRAW",list.c_str(),1);
    setenv("BB_MESH_PROBE_TRIGGER",file.string().c_str(),1);
#endif
    State s;
    s.count=30; s.bound=true; s.index_width=2;
    s.binding_count=1; s.bindings[0]=Binding{512,48,16,uint32_t(-2),12};
    for(int i=0;i<24;++i) data[6+2*i]=2+(i<3?i:0);
    for(int i=0;i<3;++i) data[512+i*16]=i+1;
    auto record=[&] { RecordRoad(c,s,1,2,runtime_memory_read_backing); };
    record(); assert(!reads);
    s.offline_armed=true;
    s.offline_started=std::chrono::steady_clock::now();
    s.index=UINTPTR_MAX-1; record(); assert(!reads);
    s.index=0; data[52]=8; record(); assert(!s.roads[0].index_matches);
    data[52]=2; data[528]=0; record(); assert(!s.roads[0].matches);
    data[528]=2; record(); assert(s.roads[0].matches==1);
    unsigned n=reads; record(); assert(n==reads);
    Config pair=c;
    auto lifted=list;
    for(size_t pos=0;pos<lifted.size();) {
        pos=lifted.find(":3:",lifted.find(":3:",pos)+3)+3;
        for(unsigned i=0;i<3;++i) lifted.replace(pos+8+24*i,8,"0000003e"); // +0.125
        pos=lifted.find(';',pos);
        if(pos==std::string::npos) break;
    }
    assert(ParseRoad(lifted,pair.roads));
    assert(!RoadReferences(pair,lifted,list));
    assert(!RoadReferences(pair,list,""));
    auto changed=list; changed[changed.find("01000000")]='2';
    assert(!RoadReferences(pair,changed,list));
    assert(RoadReferences(pair,list,list));
    State d=s;
    d.roads={};
    auto compare=[&]{RecordRoad(pair,d,1,2,runtime_memory_read_backing);};
    compare();
    assert(d.compare[0].stock==1 && d.compare[0].control==1 && !d.roads[0].matches);
    data[519]=0x3e;
    compare();
    assert(d.compare[0].stock==1 && d.compare[0].xz==2 && !d.roads[0].matches);
    data[535]=data[551]=0x3e;
    d.bindings[0].size=32;
    compare(); assert(d.compare[0].outside==1 && !d.roads[0].matches);
    d.bindings[0].size=48;
    pair.roads[0].indices[46]=1; // control passes, primary window diverges
    compare(); assert(!d.roads[0].matches);
    pair.roads[0].indices[46]=0;
    compare(); assert(d.roads[0].matches==1);
    n=reads; compare(); assert(n==reads);
    data[519]=data[535]=data[551]=0;
    s.count=33; record(); assert(s.roads[1].matches==1);
    s.count=36; s.roads[2].attempts=1024; record(); assert(!s.roads[2].matches);
    s.count=39; s.index_width=4;
    for(unsigned i=0;i<24;++i) {
        const uint32_t v=2+(i<3?i:0);
        std::memcpy(data.data()+12+i*4,&v,4);
    }
    record(); assert(s.roads[3].matches==1);
    auto draw=[&](bool indirect,unsigned count,unsigned instances) {
        Begin(true,39,indirect);
        IndexBound(0,4,0,0);
        Observe(s.bindings[0]);
        Recorded(1,2,count,instances);
    };
    n=reads;
    draw(false,39,1);
    assert(reads==n);
    auto* f=std::fopen(file.string().c_str(),"wx");
    assert(f); std::fclose(f);
    state.poll-=std::chrono::seconds(1);
    draw(true,39,1);
    draw(false,36,1);
    draw(false,39,0);
    assert(reads==n);
    draw(false,39,1);
    assert(state.roads[3].matches==BB_DIAGNOSTICS);
    assert(reads==n+4*BB_DIAGNOSTICS);
    assert(std::filesystem::remove(file));
}
