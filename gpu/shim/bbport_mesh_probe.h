// Optional, bounded read-only marker probe. A recorded draw is not proof of visible pixels.
#pragma once
#include "bbport_diagnostics.h"
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
#include <atomic>
#include <cmath>
#include <string_view>

extern "C" int runtime_memory_read_backing(uintptr_t, void*, uint64_t);
namespace BbMeshProbe {
using Read = int (*)(uintptr_t, void*, uint64_t);
struct Spec {
    uint32_t stride=0, width=0, samples=0, count=0, first=0;
    std::array<unsigned char,96> positions{};
    std::array<unsigned char,48> indices{};
};
inline bool Parse(std::string_view text, Spec& output) {
    Spec s;
    if (text.size()>400 || text.substr(0,3)!="v1:") return false;
    text.remove_prefix(3);
    for (auto* number : {&s.stride,&s.width,&s.samples,&s.count,&s.first}) {
        size_t i=0;
        while (i<text.size() && text[i]>='0' && text[i]<='9') {
            if (*number>1000000) return false;
            *number=*number*10+uint32_t(text[i++]-'0');
        }
        if (!i || i==text.size() || text[i]!=':') return false;
        text.remove_prefix(i+1);
    }
    if ((s.width!=6 && s.width!=12) || s.stride<s.width || s.stride>4096 ||
        s.samples<3 || s.samples>8 || !s.count || s.count%3 || s.count>1000000 || s.first>65535) return false;
    auto hex=[&](unsigned char* out,size_t bytes) {
        if (text.size()<bytes*2) return false;
        for(size_t i=0;i<bytes*2;++i) {
            const char c=text[i];
            int n=c>='0' && c<='9' ? c-'0' : c>='a' && c<='f' ? c-'a'+10 : -1;
            if(n<0) return false;
            out[i/2]=static_cast<unsigned char>((out[i/2]<<4)|n);
        }
        text.remove_prefix(bytes*2); return true;
    };
    if (!hex(s.positions.data(),s.width*s.samples) || text.empty() || text.front()!=':') return false;
    text.remove_prefix(1);
    if (!hex(s.indices.data(),std::min(24u,s.count)*2) || !text.empty()) return false;
    output=s; return true;
}
// Values describe CPU backing bytes, not GPU completion or shader semantics.
enum class Gate { Match, Stride, Format, Base, Range, Read, Prefix, Width };
struct Indices { std::array<uint32_t,24> values{}; uint32_t size=0; };
inline Gate ReadIndices(uintptr_t address,uint32_t width,uint32_t count,Indices& out,Read read) {
    if(width!=2 && width!=4) return Gate::Width;
    const uint32_t n=std::min(24u,count), bytes=n*width;
    if(!n || address>UINTPTR_MAX-bytes) return Gate::Range;
    std::array<unsigned char,96> raw{};
    if(!read(address,raw.data(),bytes)) return Gate::Read;
    out={}; out.size=n;
    for(uint32_t i=0;i<n;++i)
        for(uint32_t k=0;k<width;++k) out.values[i]|=uint32_t(raw[i*width+k])<<(8*k);
    return Gate::Match;
}
// -2: incompatible sample length; -1: all sampled differences agree.
inline int IndexMismatch(const Spec& s,const Indices& actual,int64_t& delta) {
    if(!actual.size || actual.size!=std::min(24u,s.count)) return -2;
    for(uint32_t i=0;i<actual.size;++i) {
        const uint32_t expected=uint32_t(s.indices[2*i])|uint32_t(s.indices[2*i+1])<<8;
        const int64_t difference=int64_t(actual.values[i])-expected;
        if(!i) delta=difference;
        else if(difference!=delta) return int(i);
    }
    return -1;
}
inline bool IndexDelta(const Spec& s,const Indices& actual,int64_t& delta) {
    return IndexMismatch(s,actual,delta)==-1;
}
struct Binding {
    uintptr_t address=0; uint64_t size=0;
    uint32_t stride=0, base_vertex=0, width=0, format=0, location=0, offset=0;
    bool per_vertex=true;
};
inline Gate ReadVertex(const Binding& b,int64_t vertex,void* bytes,Read read) {
    if(!b.per_vertex || (b.width!=6 && b.width!=12)) return Gate::Format;
    if(!b.stride || b.stride>4096) return Gate::Stride;
    if(vertex<0) return Gate::Base;
    if(uint64_t(vertex)>(UINT64_MAX-b.offset-b.width)/b.stride) return Gate::Range;
    const uint64_t start=uint64_t(vertex)*b.stride+b.offset, end=start+b.width;
    if(end>b.size || b.address>UINTPTR_MAX-end) return Gate::Range;
    return read(b.address+start,bytes,b.width) ? Gate::Match : Gate::Read;
}
inline Gate Positions(const Spec& s,const Binding& b,int64_t delta,Read read) {
    if(b.stride!=s.stride) return Gate::Stride;
    if(!b.per_vertex || b.width!=s.width) return Gate::Format;
    const int64_t first=int64_t(int32_t(b.base_vertex))+s.first+delta;
    std::array<unsigned char,12> row{};
    for(uint32_t i=0;i<s.samples;++i) {
        Gate g=ReadVertex(b,first+i,row.data(),read);
        if(g!=Gate::Match) return g;
        if(std::memcmp(row.data(),s.positions.data()+i*s.width,s.width)) return Gate::Prefix;
    }
    return Gate::Match;
}
// Decode only the float/half XYZ formats explicitly identified by the renderer.
inline bool FiniteXYZ(const unsigned char* bytes,uint32_t width) {
    for(unsigned i=0;i<3;++i) {
        if(width==6) {
            const uint16_t h=uint16_t(bytes[2*i])|uint16_t(bytes[2*i+1])<<8;
            if((h&0x7c00)==0x7c00) return false;
        } else if(width==12) {
            float v; std::memcpy(&v,bytes+4*i,4); if(!std::isfinite(v)) return false;
        } else return false;
    }
    return true;
}
struct Control {
    bool armed=false, captured=false, validated=false;
    uint32_t attempts=0, count=0, width=0, format=0, stride=0, location=0, offset=0;
    uint64_t serial=0, vs=0, ps=0;
    Indices indices;
    std::array<uint32_t,3> vertices{};
    std::array<unsigned char,36> bytes{};
};
inline bool ControlSample(Control& control,bool capture,uint64_t serial,uint64_t vs,uint64_t ps,
                          uint32_t count,const Indices& indices,const Binding& b,Read read) {
    if(!capture && (serial<=control.serial || vs!=control.vs || ps!=control.ps || count!=control.count ||
        b.width!=control.width || b.format!=control.format || b.stride!=control.stride ||
        b.location!=control.location || b.offset!=control.offset ||
        indices.size!=control.indices.size || indices.values!=control.indices.values)) return false;
    std::array<uint32_t,3> selected{}; unsigned n=0;
    for(uint32_t i=0;i<indices.size && n<3;++i) {
        bool duplicate=false;
        for(unsigned j=0;j<n;++j) duplicate|=selected[j]==indices.values[i];
        if(!duplicate) selected[n++]=indices.values[i];
    }
    if(n!=3) return false;
    std::array<unsigned char,36> bytes{};
    for(unsigned i=0;i<3;++i) {
        if(ReadVertex(b,int64_t(int32_t(b.base_vertex))+selected[i],bytes.data()+i*12,read)!=Gate::Match ||
           !FiniteXYZ(bytes.data()+i*12,b.width)) return false;
    }
    if(!capture) return selected==control.vertices && bytes==control.bytes;
    control.captured=true; control.serial=serial; control.vs=vs; control.ps=ps;
    control.count=count; control.width=b.width; control.format=b.format; control.stride=b.stride;
    control.location=b.location; control.offset=b.offset; control.indices=indices;
    control.vertices=selected; control.bytes=bytes;
    return true;
}
// Separate from the contiguous vertex-prefix probe. Each entry supplies
// an index element offset, 24 indices there and XYZ of the first triangle
// in *index order*. The four ground draws share vertex storage.
using RoadSpecs=std::array<Spec,4>;
inline bool ParseRoad(std::string_view text,RoadSpecs& out) {
    RoadSpecs specs{};
    for(unsigned i=0;i<specs.size();++i) {
        const auto end=text.find(';');
        auto& s=specs[i];
        if((end==text.npos)!=(i+1==specs.size()) || !Parse(text.substr(0,end),s) ||
           s.stride!=16 || s.width!=12 || s.samples!=3 || s.first%3 || s.first+24>s.count) return false;
        for(unsigned j=0;j<i;++j) if(s.count==specs[j].count) return false;
        for(unsigned j=0;j<3;++j) {
            if(!FiniteXYZ(s.positions.data()+12*j,12)) return false;
            for(unsigned k=0;k<j;++k)
                if(!std::memcmp(s.indices.data()+2*j,s.indices.data()+2*k,2)) return false;
        }
        if(end!=text.npos) text.remove_prefix(end+1);
    }
    out=specs;
    return true;
}
struct Config {
    bool road=false, enabled=false, offline=false, paired=false, spread=false;
    RoadSpecs roads{},reference{},anchors{};
    bool compare=false;
    Spec spec, second;
    const char* trigger=nullptr;
    const char* offline_trigger=nullptr;
};
// The anchor is the exact 24-index window and stock positions that matched on
// the earlier AI drive. Its XZ check tolerates a Y-only edit at that offset.
inline bool RoadReferences(Config& c,std::string_view stock,std::string_view anchors) {
    RoadSpecs refs{},control{};
    if(!ParseRoad(stock,refs) || !ParseRoad(anchors,control)) return false;
    for(unsigned i=0;i<4;++i) {
        const auto& a=c.roads[i];
        const auto& b=refs[i];
        if(a.count!=b.count || a.count!=control[i].count || a.first!=b.first ||
           a.indices!=b.indices) return false;
        for(unsigned j=0;j<36;j+=12) {
            if(std::memcmp(&a.positions[j],&b.positions[j],4) ||
               std::memcmp(&a.positions[j+8],&b.positions[j+8],4)) return false;
            float before,after;
            std::memcpy(&before,&b.positions[j+4],4);
            std::memcpy(&after,&a.positions[j+4],4);
            if(!(after-before>=.08f && after-before<=.161f)) return false;
        }
    }
    c.reference=refs;
    c.anchors=control;
    c.compare=true;
    return true;
}
inline const Config& Configuration() {
    static const Config config=[] {
        Config c;
        if(const char* e=BB_DIAGNOSTIC_ENV("BB_MESH_PROBE")) {
            c.offline=Parse(e,c.spec);
            if(!c.offline) std::fputs("MeshProbe: invalid offline signature; offline matching disabled\n",stderr);
        }
        c.trigger=BB_DIAGNOSTIC_ENV("BB_MESH_PROBE_CONTROL");
        if(c.trigger && !*c.trigger) c.trigger=nullptr;
        c.offline_trigger=BB_DIAGNOSTIC_ENV("BB_MESH_PROBE_TRIGGER");
        if(c.offline_trigger && !*c.offline_trigger) {
            c.offline=false;
            std::fputs("MeshProbe: empty offline trigger; offline matching disabled\n",stderr);
        }
        if(const char* second=BB_DIAGNOSTIC_ENV("BB_MESH_PROBE_SECOND")) {
            c.paired=c.offline && Parse(second,c.second) && c.second.count!=c.spec.count &&
                c.offline_trigger && *c.offline_trigger;
            if(!c.paired) {
                c.offline=false;
                std::fputs("MeshProbe: invalid pair or missing trigger; offline matching disabled\n",stderr);
            } else std::fprintf(stderr,"MeshProbe: pair configured counts=%u,%u; shared 4096-candidate budget per lane; 90-second deadline after arming\n",
                               c.spec.count,c.second.count);
        }
        if(const char* policy=BB_DIAGNOSTIC_ENV("BB_MESH_PROBE_SPREAD")) {
            c.spread=c.paired && std::strcmp(policy,"1")==0;
            if(!c.spread) {
                c.paired=c.offline=false;
                std::fputs("MeshProbe: invalid spread policy or pair; offline matching disabled\n",stderr);
            } else std::fputs("MeshProbe: spread admission; 32 windows over 90 seconds; 64 samples per count per window; compatible bindings only; no quota carry\n",stderr);
        }
        if(const char* road=BB_DIAGNOSTIC_ENV("BB_ROAD_DRAW")) {
            if(c.trigger || BB_DIAGNOSTIC_ENV("BB_MESH_PROBE") || BB_DIAGNOSTIC_ENV("BB_MESH_PROBE_SECOND") ||
               BB_DIAGNOSTIC_ENV("BB_MESH_PROBE_SPREAD") || !c.offline_trigger || !*c.offline_trigger ||
               !ParseRoad(road,c.roads)) {
                std::fputs("RoadDraw: invalid configuration, disabled\n",stderr);
                return Config{};
            }
            const char* refs=BB_DIAGNOSTIC_ENV("BB_ROAD_REFERENCE");
            const char* anchors=BB_DIAGNOSTIC_ENV("BB_ROAD_ANCHOR");
            if(refs || anchors) {
                if(!refs || !anchors || !RoadReferences(c,refs,anchors)) {
                    std::fputs("RoadDraw: invalid comparison, disabled\n",stderr);
                    return Config{};
                }
                std::fputs("RoadPair: enabled same-draw comparison\n",stderr);
            }
            c.enabled=c.road=true;
            std::fputs("RoadDraw: configured 4 slots, 1024 candidates each per lane, direct recording only\n",stderr);
            return c;
        }
        c.enabled=c.offline || c.trigger;
        if(c.enabled) std::fprintf(stderr,"MeshProbe: progressive-v2 enabled offline=%d control=%s; CPU backing bytes at direct draw recording, not visibility\n",
                                  int(c.offline),c.trigger ? "waiting-for-trigger-file" : "off");
        if(c.offline && c.offline_trigger)
            std::fputs("MeshProbe: offline waiting-for-trigger-file; 4096 equal-count candidates per lane; stop on first paired match\n",stderr);
        return c;
    }();
    return config;
}
inline std::atomic<unsigned> next_lane{0};
struct State {
    unsigned lane=next_lane.fetch_add(1), binding_count=0, detail_logs=0, vertex_logs=0;
    bool indexed=false, bound=false;
    uint32_t count=0, index_width=0, index_offset=0;
    uintptr_t index=0, index_base=0;
    std::array<Binding,32> bindings{};
    Control control;
    bool offline_armed=false, offline_finished=false, offline_ended=false;
    struct Coverage { uint32_t attempts=0, readable=0, index_matches=0, matches=0; };
    std::array<Coverage,2> coverage{};
    std::array<Coverage,4> roads{};
    struct Comparison {
        unsigned anchor_indices=0,control=0,compatible=0,failed=0,outside=0,stock=0,xz=0,logged=0;
    };
    std::array<Comparison,4> compare{};
    struct Admission {
        uint64_t considered=0, metadata_rejected=0, quota_skipped=0;
        uint32_t windows_sampled=0, detail_logs=0, vertex_logs=0;
        std::array<uint16_t,32> used{};
    };
    std::array<Admission,2> admission{};
    std::chrono::steady_clock::time_point offline_started{};
    uint32_t offline_attempts=0;
    uint64_t direct=0, indirect=0, serial=0, nonindexed=0, count_mismatch=0, count_equal=0,
        missing_index=0, index_read=0, index_range=0, index_type=0, index_prefix=0,
        index_exact=0, index_rebased=0, stride=0, format=0, base=0, range=0, vertex_read=0,
        position_prefix=0, position_unpaired=0, exact_recorded=0, rebased_recorded=0,
        no_bindings=0, binding_overflow=0, stale_record=0, control_index_fail=0, base_zero_match=0;
    std::chrono::steady_clock::time_point last=std::chrono::steady_clock::now(), poll=last-std::chrono::seconds(2);
};
inline thread_local State state;
inline bool OfflineActive() {
    const auto& c=Configuration();
    return c.offline && (!c.offline_trigger ||
        (state.offline_armed && !state.offline_finished && !state.offline_ended && state.offline_attempts<4096));
}
inline const Spec* SpecForCount(uint32_t count) {
    const auto& c=Configuration();
    if(count==c.spec.count) return &c.spec;
    return c.paired && count==c.second.count ? &c.second : nullptr;
}
// Only reject metadata that necessarily fails the existing Positions() check.
// No shape/record-count assumption, address cache, guest read or resource inference.
inline bool AdmitSpread(const Spec& spec,unsigned slot) {
    auto& a=state.admission[slot]; ++a.considered;
    bool compatible=false;
    for(unsigned i=0;i<state.binding_count;++i) {
        const auto& b=state.bindings[i];
        compatible|=b.per_vertex && b.stride==spec.stride && b.width==spec.width;
    }
    if(!compatible) { ++a.metadata_rejected; return false; }
    const auto ms=std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now()-state.offline_started).count();
    const auto window=ms<0 ? 0u : ms>=90000 ? 32u : unsigned(ms*32/90000);
    if(window>=32 || a.used[window]>=64) { ++a.quota_skipped; return false; }
    ++a.used[window]; a.windows_sampled|=uint32_t(1)<<window; return true;
}
// Each recording lane owns its coverage and closes it on that same thread.
// There is no cross-thread snapshot masquerading as a final result.
inline void FinishPair() {
    const auto& c=Configuration(); auto& s=state;
    if(!c.paired || !s.offline_armed || s.offline_ended) return;
    const char* reason=s.offline_finished ? "matched" : s.offline_attempts>=4096 ? "budget" :
        std::chrono::steady_clock::now()-s.offline_started>=std::chrono::seconds(90) ? "deadline" : nullptr;
    if(!reason) return;
    s.offline_ended=true;
    for(unsigned i=0;i<2;++i) {
        const auto& v=s.coverage[i];
        const char* outcome=v.matches ? "matched" : !v.attempts ? "no-coverage" :
            !v.readable ? "unreadable-or-unbound" : "sampled-unmatched";
        std::fprintf(stderr,"MeshProbe: pair-result lane=%u count=%u reason=%s outcome=%s attempts=%u index-readable=%u index-matches=%u paired-matches=%u; direct recorded draws only, no visibility claim\n",
            s.lane,i ? c.second.count : c.spec.count,reason,outcome,v.attempts,v.readable,v.index_matches,v.matches);
        if(c.spread) {
            const auto& a=s.admission[i];
            std::fprintf(stderr,"MeshProbe: pair-admission lane=%u count=%u considered=%llu metadata-rejected=%llu quota-skipped=%llu sampled-windows=0x%08x admitted=%u\n",
                s.lane,i ? c.second.count : c.spec.count,(unsigned long long)a.considered,
                (unsigned long long)a.metadata_rejected,(unsigned long long)a.quota_skipped,a.windows_sampled,v.attempts);
        }
    }
}
struct PairCompletion { ~PairCompletion() { FinishPair(); } };
inline void Progress() {
    const auto now=std::chrono::steady_clock::now();
    if(now-state.last<std::chrono::seconds(5)) return;
    auto& s=state;
    std::fprintf(stderr,"MeshProbe: lane=%u direct=%llu indirect-unchecked=%llu nonindexed=%llu count-equal=%llu count-mismatch=%llu missing-index=%llu index-read-fail=%llu index-range=%llu index-type=%llu index-prefix-mismatch=%llu index-exact=%llu index-rebased=%llu no-bindings=%llu binding-overflow=%llu stride=%llu format-or-rate=%llu base-negative=%llu vertex-range=%llu vertex-read-fail=%llu position-prefix-mismatch=%llu position-unpaired=%llu exact-recorded=%llu rebased-recorded=%llu stale-record=%llu base-zero-only=%llu control-attempts=%u control-index-fail=%llu control-captured=%d control-validated=%d\n",
        s.lane,(unsigned long long)s.direct,(unsigned long long)s.indirect,(unsigned long long)s.nonindexed,
        (unsigned long long)s.count_equal,(unsigned long long)s.count_mismatch,(unsigned long long)s.missing_index,
        (unsigned long long)s.index_read,(unsigned long long)s.index_range,(unsigned long long)s.index_type,
        (unsigned long long)s.index_prefix,(unsigned long long)s.index_exact,(unsigned long long)s.index_rebased,
        (unsigned long long)s.no_bindings,(unsigned long long)s.binding_overflow,(unsigned long long)s.stride,
        (unsigned long long)s.format,(unsigned long long)s.base,(unsigned long long)s.range,
        (unsigned long long)s.vertex_read,(unsigned long long)s.position_prefix,(unsigned long long)s.position_unpaired,
        (unsigned long long)s.exact_recorded,(unsigned long long)s.rebased_recorded,(unsigned long long)s.stale_record,
        (unsigned long long)s.base_zero_match,
        s.control.attempts,(unsigned long long)s.control_index_fail,int(s.control.captured),int(s.control.validated));
    if(Configuration().offline && Configuration().offline_trigger)
        std::fprintf(stderr,"MeshProbe: lane=%u offline-status armed=%d attempts=%u/4096 matched=%d complete=%d\n",
            s.lane,int(s.offline_armed),s.offline_attempts,int(s.offline_finished),
            int(s.offline_finished || s.offline_ended || s.offline_attempts>=4096));
    s.last=now;
}
inline void Begin(bool indexed,uint32_t count,bool indirect=false) {
    const auto& c=Configuration(); if(!c.enabled) return;
    state.indexed=indexed && !indirect; state.bound=false; state.binding_count=0; state.count=count;
    ++state.serial;
    if(indirect) ++state.indirect; else ++state.direct;
    if(c.road) {
        if(state.lane<8 && !state.offline_armed) {
            const auto now=std::chrono::steady_clock::now();
            if(now-state.poll>=std::chrono::milliseconds(200)) {
                state.poll=now;
                if(FILE* f=std::fopen(c.offline_trigger,"rb")) {
                    std::fclose(f); state.offline_armed=true; state.offline_started=now;
                    std::fprintf(stderr,"RoadDraw: lane=%u armed\n",state.lane);
                }
            }
        }
        return;
    }
    FinishPair();
    Progress();
    const auto now=std::chrono::steady_clock::now();
    if(((c.trigger && !state.control.armed) || (c.offline && c.offline_trigger && !state.offline_armed)) &&
       now-state.poll>=std::chrono::seconds(1)) {
        state.poll=now;
        if(c.trigger && !state.control.armed) if(FILE* f=std::fopen(c.trigger,"rb")) {
            std::fclose(f); state.control.armed=true;
            std::fprintf(stderr,"MeshProbe: lane=%u positive-control armed; budget=4096 sampled draws\n",state.lane);
        }
        if(c.offline && c.offline_trigger && !state.offline_armed)
            if(FILE* f=std::fopen(c.offline_trigger,"rb")) {
                std::fclose(f); state.offline_armed=true; state.offline_started=now;
                std::fprintf(stderr,"MeshProbe: lane=%u offline armed; 4096 equal-count candidates, one match; recorded draws only\n",state.lane);
            }
    }
}
inline void IndexBound(uintptr_t address,uint32_t width,uintptr_t base,uint32_t offset) {
    if(!Configuration().enabled) return;
    state.index=address; state.index_width=width; state.index_base=base; state.index_offset=offset; state.bound=true;
}
inline int RoadSlot(const Config& c,const State& s) {
    if(s.offline_armed)
        for(unsigned i=0;i<c.roads.size();++i)
            if(c.roads[i].count==s.count && !s.roads[i].matches && s.roads[i].attempts<1024) return int(i);
    return -1;
}
inline bool RoadIndices(const State& s,const Spec& spec,Indices& indices,Read read) {
    const uint64_t skip=uint64_t(spec.first)*s.index_width;
    return s.bound && skip<=UINTPTR_MAX-s.index &&
           ReadIndices(s.index+skip,s.index_width,24,indices,read)==Gate::Match;
}
struct RoadSample {
    std::array<uint32_t,9> xyz{};
    unsigned stock=0,raised=0,xz=0;
};
inline Gate SampleCorners(const Binding& b,const Indices& indices,const Spec& stock,
                          const Spec& raised,RoadSample& result,Read read) {
    if(b.width!=12 || b.stride!=16 || !b.per_vertex || indices.size<3) return Gate::Format;
    for(unsigned j=0;j<3;++j) {
        auto* row=result.xyz.data()+3*j;
        auto g=ReadVertex(b,int64_t(indices.values[j])+int32_t(b.base_vertex),row,read);
        if(g!=Gate::Match) return g;
        const auto* before=stock.positions.data()+12*j;
        if(!std::memcmp(row,before,4) && !std::memcmp(row+2,before+8,4)) result.xz|=1u<<j;
        if(!std::memcmp(row,before,12)) result.stock|=1u<<j;
        if(!std::memcmp(row,raised.positions.data()+12*j,12)) result.raised|=1u<<j;
    }
    return Gate::Match;
}
// One sample of each corner for both hypotheses. A partial index match or
// a control at another offset can never turn into a positive draw match.
inline const Binding* CompareRoad(const Config& c,State& s,int slot,const Indices& indices,
                                  int mismatch,int64_t delta,Read read) {
    auto& counts=s.compare[slot];
    Indices anchor;
    int64_t control_delta=0;
    bool valid=RoadIndices(s,c.anchors[slot],anchor,read) &&
               IndexDelta(c.anchors[slot],anchor,control_delta);
    if(!valid && mismatch!=-1) return nullptr;
    if(valid) ++counts.anchor_indices;
    unsigned best=0;
    const Binding* selected=nullptr;
    RoadSample sample{};
    bool control=false,stock=false,raised=false;
    for(unsigned i=0;i<s.binding_count;++i) {
        const auto& b=s.bindings[i];
        if(b.width!=12 || b.stride!=16 || !b.per_vertex) continue;
        ++counts.compatible;
        RoadSample a{},v{};
        const bool anchored=valid &&
            SampleCorners(b,anchor,c.anchors[slot],c.anchors[slot],a,read)==Gate::Match && a.xz==7;
        control|=anchored;
        auto g=SampleCorners(b,indices,c.reference[slot],c.roads[slot],v,read);
        if(g!=Gate::Match) {
            if(g==Gate::Read) ++counts.failed;
            else ++counts.outside;
            continue;
        }
        const bool original=mismatch==-1 && v.stock==7;
        const bool modified=mismatch==-1 && v.raised==7;
        stock|=original;
        raised|=modified;
        const unsigned score=1+16*modified+8*original+4*(v.xz==7)+2*anchored;
        if(score>best) { best=score; sample=v; selected=&b; }
    }
    counts.control+=control;
    counts.stock+=stock;
    counts.xz+=sample.xz==7;
    const unsigned kind=raised?1u:stock?2u:sample.xz==7?4u:control?8u:16u;
    if(!(counts.logged&kind)) {
        counts.logged|=kind;
        const Binding empty{};
        const auto& b=selected?*selected:empty;
        const auto& p=sample.xyz;
        std::fprintf(stderr,"RoadPair: lane=%u slot=%d serial=%llu mismatch=%d delta=%lld anchor_indices=%d anchor_delta=%lld anchor_xz=%d bindings=%u sampled=%d vb=0x%llx size=%llu base=%d offset=%u format=%u actual=%u,%u,%u stock_mask=%u visual_mask=%u xz_mask=%u xyz_bits=%08x,%08x,%08x,%08x,%08x,%08x,%08x,%08x,%08x\n",
            s.lane,slot,(unsigned long long)s.serial,mismatch,(long long)delta,int(valid),(long long)control_delta,
            int(control),s.binding_count,int(selected!=nullptr),(unsigned long long)b.address,(unsigned long long)b.size,
            int32_t(b.base_vertex),b.offset,b.format,indices.values[0],indices.values[1],indices.values[2],
            sample.stock,sample.raised,sample.xz,p[0],p[1],p[2],p[3],p[4],p[5],p[6],p[7],p[8]);
    }
    return raised?selected:nullptr;
}
inline void RecordRoad(const Config& c,State& s,uint64_t vs,uint64_t ps,Read read) {
    const int slot=RoadSlot(c,s);
    if(slot<0) return;
    auto& stats=s.roads[slot]; ++stats.attempts;
    const auto& spec=c.roads[slot];
    int64_t delta=0;
    Indices indices;
    const Binding* match=nullptr;
    const auto prior=s.compare[slot].logged;
    if(RoadIndices(s,spec,indices,read)) {
        ++stats.readable;
        const int mismatch=IndexMismatch(spec,indices,delta);
        if(mismatch==-1) ++stats.index_matches;
        if(c.compare) {
            match=CompareRoad(c,s,slot,indices,mismatch,delta,read);
            if(match) ++stats.matches;
        } else if(mismatch==-1) {
            for(unsigned i=0;i<s.binding_count;++i) {
                const auto& b=s.bindings[i];
                if(b.width!=12 || b.stride!=16 || !b.per_vertex) continue;
                unsigned j=0;
                for(;j<3;++j) {
                    unsigned char row[12];
                    const auto vertex=int64_t(indices.values[j])+int32_t(b.base_vertex);
                    if(ReadVertex(b,vertex,row,read)!=Gate::Match ||
                       std::memcmp(row,spec.positions.data()+12*j,12)) break;
                }
                if(j==3) { match=&b; ++stats.matches; break; }
            }
        }
    }
    if(match || prior!=s.compare[slot].logged || !(stats.attempts & (stats.attempts-1))) {
        if(c.compare) {
            const auto& v=s.compare[slot];
            std::fprintf(stderr,"RoadCounts: lane=%u slot=%d attempts=%u anchor_indices=%u anchor_xz=%u compatible_bindings=%u read_fail=%u outside=%u xyz_xz=%u stock=%u visual=%u\n",
                s.lane,slot,stats.attempts,v.anchor_indices,v.control,v.compatible,v.failed,v.outside,v.xz,v.stock,stats.matches);
        }
        auto elapsed=std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::steady_clock::now()-s.offline_started).count();
        std::fprintf(stderr,"RoadDraw: lane=%u slot=%d count=%u offset=%u attempts=%u readable=%u indices=%u matched=%u "
            "serial=%llu ms=%lld delta=%lld index=0x%llx vertex=0x%llx base=%d vs=%llx ps=%llx\n",
            s.lane,slot,s.count,spec.first,stats.attempts,stats.readable,stats.index_matches,stats.matches,
            (unsigned long long)s.serial,(long long)elapsed,(long long)delta,(unsigned long long)(s.bound?s.index:0),
            (unsigned long long)(match?match->address:0),match?int32_t(match->base_vertex):0,
            (unsigned long long)vs,(unsigned long long)ps);
    }
}
inline void Observe(const Binding& b) {
    const auto& c=Configuration();
    if(!c.enabled || !state.indexed) return;
    const bool candidate=c.road ? RoadSlot(c,state)>=0 : OfflineActive() && SpecForCount(state.count);
    const auto& control=state.control;
    if(!candidate && !(control.armed && !control.validated && control.attempts<4096 && state.count>=12 &&
                       (!control.captured || state.count==control.count))) return;
    if(state.binding_count<state.bindings.size()) state.bindings[state.binding_count++]=b;
    else ++state.binding_overflow;
}
inline void Recorded(uint64_t vs,uint64_t ps,uint32_t count,uint32_t instances) {
    const auto& c=Configuration(); if(!c.enabled) return;
    auto& s=state;
    FinishPair();
    PairCompletion completion;
    if(!s.indexed) { ++s.nonindexed; return; }
    s.indexed=false; // Never reuse this draw's state on another callback.
    if(count!=s.count) { ++s.stale_record; return; }
    if(c.road) {
        if(instances) RecordRoad(c,s,vs,ps,runtime_memory_read_backing);
        return;
    }
    const Spec* selected=SpecForCount(count);
    const Spec& spec=selected ? *selected : c.spec;
    const bool active=OfflineActive(), count_candidate=active && selected;
    const unsigned slot=c.paired && selected==&c.second ? 1 : 0;
    const bool offline=count_candidate && (!c.spread || AdmitSpread(spec,slot));
    auto& coverage=s.coverage[slot];
    if(offline && c.paired) ++coverage.attempts;
    if(active) ++(count_candidate ? s.count_equal : s.count_mismatch);
    auto& control=s.control;
    const bool trial=control.armed && !control.validated && control.attempts<4096 && count>=12 &&
        (!control.captured || (count==control.count && vs==control.vs && ps==control.ps));
    if(!offline && !trial) return;
    if(offline && c.offline_trigger && ++s.offline_attempts==4096)
        std::fprintf(stderr,"MeshProbe: lane=%u offline final candidate; budget=4096; no further offline samples\n",s.lane);
    if(!s.bound) { ++s.missing_index; return; }
    if(trial) ++control.attempts;
    Indices indices;
    const Gate gate=ReadIndices(s.index,s.index_width,count,indices,runtime_memory_read_backing);
    int64_t delta=0;
    const bool index_match=gate==Gate::Match && offline && IndexDelta(spec,indices,delta);
    if(offline && c.paired) {
        if(gate==Gate::Match) ++coverage.readable;
        if(index_match) ++coverage.index_matches;
    }
    if(offline) {
        if(gate==Gate::Read) ++s.index_read;
        else if(gate==Gate::Range) ++s.index_range;
        else if(gate==Gate::Width) ++s.index_type;
        else if(!index_match) ++s.index_prefix;
        else ++(delta ? s.index_rebased : s.index_exact);
        auto& details=c.spread ? s.admission[slot].detail_logs : s.detail_logs;
        if(details<6) {
            ++details;
            std::fprintf(stderr,"MeshProbe: lane=%u candidate ib=0x%llx base=0x%llx element-offset=%u width=%u count=%u read-status=%d index-match=%d delta=%lld prefix=%u,%u,%u expected=%u,%u,%u vs=%llx ps=%llx\n",
                s.lane,(unsigned long long)s.index,(unsigned long long)s.index_base,s.index_offset,s.index_width,count,
                int(gate),int(index_match),(long long)(index_match ? delta : 0),indices.values[0],indices.values[1],indices.values[2],
                unsigned(spec.indices[0]|unsigned(spec.indices[1])<<8),
                unsigned(spec.indices[2]|unsigned(spec.indices[3])<<8),
                unsigned(spec.indices[4]|unsigned(spec.indices[5])<<8),
                (unsigned long long)vs,(unsigned long long)ps);
            if(c.spread && gate==Gate::Match) {
                int64_t initial=0; const int at=IndexMismatch(spec,indices,initial);
                const unsigned expected=at>=0 ? unsigned(spec.indices[2*at]|unsigned(spec.indices[2*at+1])<<8) : 0;
                std::fprintf(stderr,"MeshProbe: index-difference lane=%u count=%u first-delta=%lld mismatch-at=%d expected=%u actual=%u\n",
                    s.lane,count,(long long)initial,at,expected,at>=0 ? indices.values[at] : 0);
            }
        }
    }
    if(trial && gate!=Gate::Match) ++s.control_index_fail;
    if(!s.binding_count) ++s.no_bindings;
    bool position_match=false;
    Binding matched_binding{};
    for(unsigned i=0;i<s.binding_count;++i) {
        const Binding& b=s.bindings[i];
        if(offline && !position_match) {
            Gate p=Positions(spec,b,index_match ? delta : 0,runtime_memory_read_backing);
            auto& vertex_logs=c.spread ? s.admission[slot].vertex_logs : s.vertex_logs;
            if(vertex_logs<6) {
                ++vertex_logs;
                std::fprintf(stderr,"MeshProbe: lane=%u vertex vb=0x%llx bytes=%llu stride=%u format=%u xyz-width=%u location=%u attr-offset=%u base-vertex=%d per-vertex=%d status=%d count=%u\n",
                    s.lane,(unsigned long long)b.address,(unsigned long long)b.size,b.stride,b.format,b.width,b.location,
                    b.offset,int32_t(b.base_vertex),int(b.per_vertex),int(p),count);
            }
            if(b.base_vertex && (p==Gate::Prefix || p==Gate::Base || p==Gate::Range)) {
                Binding zero=b; zero.base_vertex=0;
                if(Positions(spec,zero,index_match ? delta : 0,runtime_memory_read_backing)==Gate::Match)
                    ++s.base_zero_match; // Diagnostic only; never promotes a draw to a match.
            }
            switch(p) {
            case Gate::Stride: ++s.stride; break;
            case Gate::Format: ++s.format; break;
            case Gate::Base: ++s.base; break;
            case Gate::Range: ++s.range; break;
            case Gate::Read: ++s.vertex_read; break;
            case Gate::Prefix: ++s.position_prefix; break;
            case Gate::Match: position_match=true; matched_binding=b; break;
            default: break;
            }
        }
        if(trial && gate==Gate::Match && !control.validated) {
            if(!control.captured) {
                if(ControlSample(control,true,s.serial,vs,ps,count,indices,b,runtime_memory_read_backing))
                    std::fprintf(stderr,"MeshProbe: lane=%u positive-control captured serial=%llu count=%u format=%u stride=%u location=%u attr-offset=%u base-vertex=%d vb=0x%llx ib=0x%llx vs=%llx ps=%llx; requires later replay\n",
                        s.lane,(unsigned long long)s.serial,count,b.format,b.stride,b.location,b.offset,int32_t(b.base_vertex),
                        (unsigned long long)b.address,(unsigned long long)s.index,(unsigned long long)vs,(unsigned long long)ps);
            } else if(ControlSample(control,false,s.serial,vs,ps,count,indices,b,runtime_memory_read_backing)) {
                control.validated=true;
                std::fprintf(stderr,"MeshProbe: lane=%u positive-control REPLAY-MATCH capture=%llu replay=%llu; fresh index and three referenced XYZ byte samples; not donor identity or GPU completion\n",
                    s.lane,(unsigned long long)control.serial,(unsigned long long)s.serial);
            }
        }
    }
    if(position_match) {
        if(!index_match) ++s.position_unpaired;
        else {
            if(c.paired) ++coverage.matches;
            auto& matches=delta ? s.rebased_recorded : s.exact_recorded;
            if(++matches<=10) std::fprintf(stderr,"MeshProbe: lane=%u offline-%s draw-recorded #%llu delta=%lld count=%u instances=%u vs=%llx ps=%llx; no visibility claim\n",
                s.lane,delta ? "rebased" : "exact",(unsigned long long)matches,(long long)delta,count,instances,
                (unsigned long long)vs,(unsigned long long)ps);
            if(c.offline_trigger) {
                s.offline_finished=true;
                std::fprintf(stderr,"MeshProbe: lane=%u offline paired-binding serial=%llu count=%u vb=0x%llx bytes=%llu stride=%u format=%u location=%u attr-offset=%u base-vertex=%d ib=0x%llx index-width=%u index-offset=%u; offline sampling complete; byte signature association only, not resource ownership or visible pixels\n",
                    s.lane,(unsigned long long)s.serial,count,(unsigned long long)matched_binding.address,
                    (unsigned long long)matched_binding.size,matched_binding.stride,matched_binding.format,
                    matched_binding.location,matched_binding.offset,int32_t(matched_binding.base_vertex),
                    (unsigned long long)s.index,s.index_width,s.index_offset);
            }
        }
    }
    if(trial && control.attempts==4096 && !control.validated)
        std::fprintf(stderr,"MeshProbe: lane=%u positive-control budget exhausted without replay; restart for another sample\n",s.lane);
}
} // namespace BbMeshProbe
