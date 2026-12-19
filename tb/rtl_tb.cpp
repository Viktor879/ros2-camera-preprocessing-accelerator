// Cycle-accurate bus-functional test. Access to the DUT is through top-level pins only.
#include "Vcamera_top.h"
#include "cases.hpp"
#include <array>
#include <iomanip>
#include <random>
#include <utility>

namespace {
std::string result_dir="build";
constexpr uint32_t SRC=0x00100000, MID=0x00200000, MAP=0x00300000, DST=0x00400000;
struct Hold {
    bool blocked=false;
    uint64_t value=0;
    void watch(bool valid,bool ready,uint64_t now) {
        if (blocked && (!valid || value!=now))
            throw std::runtime_error("VALID or payload changed before READY");
        blocked=valid && !ready;
        value=now;
    }
};

struct Bus {
    const Case *c=nullptr;
    std::string mode;
    std::mt19937 rnd{4523};
    Bytes mid,out;
    Hold ar,aw,w,rb,bb;
    size_t nsrc=0,nmap=0,nmid=0,nout=0;
    int rc=0,wc=0,rd_delay=0,b_delay=0;
    bool reading_map=false,writing_out=false,got_aw=false,got_last=false;
    bool rv=false,bv=false,pending=false;
    std::array<uint32_t,16> payload{};
    int nw=0;
    uint64_t time=0,mid_b=0,last_b=0,first_map=0,last_input=0;
    unsigned read_bursts=0,write_bursts=0,overlap1=0,overlap2=0;
    unsigned run=0,longest=0,rwait=0,wwait=0,early_w=0;
    bool stall_injected=false;
    int quiet=0;
    uint32_t seed=4523;
    void begin(const Case &t,std::string profile,uint32_t s) {
        uint64_t t0=time;
        *this=Bus{};
        time=t0;
        seed=s; rnd.seed(s);
        c=&t; mode=profile;
        mid.resize(t.mid.size());
        out.resize(t.out.size());
    }

    void drive(Vcamera_top &d) {
        bool varying=(mode=="gaps" || mode=="stress");
        bool stress=(mode=="stress");
        uint32_t noise=varying ? rnd() : 0xffffffffu;
        bool pause_first=c && c->name=="near_unity";
        if (stress && !stall_injected && (pause_first ? nsrc>size_t(c->iw+128) :
                (nmid==c->mid.size() && mid_b && nmap>0))) {
            stall_injected=true;
            quiet=768;
        }
        d.m_axi_arready=!rc && (noise&7);
        d.m_axi_awready=!got_aw && !pending && (noise&0x38) && (!stress || nw!=0);
        d.m_axi_wready=!got_last && !pending && !quiet && (noise&0xc0);
        if (quiet) --quiet;
        if (rd_delay) --rd_delay;
        else if (rc && (noise & (stress ? 0x100 : 0x300))) rv=true;
        d.m_axi_rvalid=rv;
        d.m_axi_rlast=(rc==1);
        d.m_axi_rresp=(mode=="read_error" && !nsrc && rv) ? 2 : 0;
        if (rv) {
            const uint8_t *p=reading_map ? c->map.data()+nmap : c->input.data()+nsrc;
            d.m_axi_rdata=get32(p);
        }
        if (b_delay) --b_delay;
        else if (pending) bv=true;
        d.m_axi_bvalid=bv;
        d.m_axi_bresp=(mode=="write_error" && writing_out && bv) ? 2 : 0;
    }
    static void burst(uint32_t a,int len,int size,int kind) {
        if ((a&63) || len>15 || ((a&4095)+4*(len+1)>4096) || size!=2 || kind!=1)
            throw std::runtime_error("illegal burst geometry");
    }
    void sample(Vcamera_top &d) {
        ++time;
        if (!d.rst_n) return;
        ar.watch(d.m_axi_arvalid,d.m_axi_arready,(uint64_t(d.m_axi_araddr)<<8)|d.m_axi_arlen);
        aw.watch(d.m_axi_awvalid,d.m_axi_awready,(uint64_t(d.m_axi_awaddr)<<8)|d.m_axi_awlen);
        w.watch(d.m_axi_wvalid,d.m_axi_wready,(uint64_t(d.m_axi_wdata)<<1)|d.m_axi_wlast);
        rb.watch(d.s_axi_rvalid,d.s_axi_rready,(uint64_t(d.s_axi_rdata)<<2)|d.s_axi_rresp);
        bb.watch(d.s_axi_bvalid,d.s_axi_bready,d.s_axi_bresp);
        if (!c || last_b) {
            if (d.m_axi_arvalid || d.m_axi_awvalid || d.m_axi_wvalid)
                throw std::runtime_error("unexpected DMA while idle");
            return;
        }
        bool read=d.m_axi_rvalid && d.m_axi_rready;
        bool write=d.m_axi_wvalid && d.m_axi_wready;
        if (read && write) { if (reading_map) ++overlap2; else ++overlap1; }
        if (d.m_axi_rvalid && !d.m_axi_rready) ++rwait;
        if (d.m_axi_wvalid && !d.m_axi_wready) ++wwait;
        if (read && reading_map) longest=std::max(longest,++run);
        else run=0;

        if (d.m_axi_arvalid && d.m_axi_araddr>=MAP)
            check(mid_b!=0 && nsrc==c->input.size(),"map address before pass-1 barrier");
        if (d.m_axi_arvalid && d.m_axi_arready) {
            uint32_t a=d.m_axi_araddr;
            burst(a,d.m_axi_arlen,d.m_axi_arsize,d.m_axi_arburst);
            reading_map=(nsrc==c->input.size());
            if (reading_map && !first_map) first_map=time;
            uint32_t expected=reading_map ? MAP+nmap : SRC+nsrc;
            size_t remaining=reading_map ? c->map.size()-nmap : c->input.size()-nsrc;
            rc=int(d.m_axi_arlen)+1;
            check(a==expected && size_t(rc)*4==std::min<size_t>(64,remaining),
                  "wrong read address/length");
            ++read_bursts;
            rd_delay=mode=="stress" ? 12 : mode=="gaps" ? int(rnd()%6) : 0;
        }
        if (read) {
            if (reading_map) nmap+=4;
            else {
                nsrc+=4;
                if (nsrc==c->input.size()) last_input=time;
            }
            --rc; rv=false;
        }
        // The slave may take all write data before receiving its address.
        if (d.m_axi_awvalid && d.m_axi_awready) {
            uint32_t a=d.m_axi_awaddr;
            burst(a,d.m_axi_awlen,d.m_axi_awsize,d.m_axi_awburst);
            writing_out=(nmid==mid.size());
            if (writing_out) check(mid_b && first_map,"early output address");
            uint32_t expected=writing_out ? DST+nout : MID+nmid;
            size_t remaining=writing_out ? out.size()-nout : mid.size()-nmid;
            wc=int(d.m_axi_awlen)+1;
            check(a==expected && size_t(wc)*4==std::min<size_t>(64,remaining),
                  "wrong write address/length");
            ++write_bursts;
            got_aw=true;
        }
        if (write) {
            if (!got_aw) ++early_w;
            check(nw<16 && d.m_axi_wstrb==15,"write overrun or wrong strobe");
            payload[nw++]=d.m_axi_wdata;
            got_last=d.m_axi_wlast;
        }
        if (got_aw && got_last && !pending) {
            check(nw==wc,"incorrect WLAST beat");
            Bytes &buf=writing_out ? out : mid;
            size_t &idx=writing_out ? nout : nmid;
            for (int i=0;i<wc;i++)
                for (int lane=0;lane<4;lane++)
                    buf.at(idx++)=uint8_t(payload[i]>>(lane*8));
            pending=true;
            b_delay=mode=="stress" ? 28 : mode=="gaps" ? int(rnd()%13) : 0;
            if (mode=="stress" && idx==buf.size()) b_delay=101;
        }
        if (d.m_axi_bvalid && d.m_axi_bready) {
            if (!writing_out && nmid==mid.size()) mid_b=time;
            if (writing_out && nout==out.size()) last_b=time;
            got_aw=got_last=pending=bv=false;
            nw=0;
        }
    }
};

struct Driver {
    Vcamera_top d;
    Bus bus;
    Driver() {
        d.clk=1; d.rst_n=0;
        d.s_axi_awvalid=d.s_axi_wvalid=d.s_axi_bready=0;
        d.s_axi_arvalid=d.s_axi_rready=0;
        d.eval();
        for (int i=0;i<5;i++) tick();
        d.rst_n=1;
        tick();
    }
    void tick() {
        // Change the source after the previous rising edge, then hold
        // every input through falling-edge capture and rising-edge transfer.
        bus.drive(d);
        d.eval();
        d.clk=0; d.eval();
        bus.sample(d);
        d.clk=1; d.eval();
    }
    uint64_t wr(uint8_t reg,uint32_t data,int split=0,int resp=0,int strb=15) {
        check(d.s_axi_awready && d.s_axi_wready,"Lite write not ready");
        d.s_axi_awaddr=reg; d.s_axi_wdata=data; d.s_axi_wstrb=strb;
        d.s_axi_awvalid=split>=0; d.s_axi_wvalid=split<=0;
        tick();
        if (split) {
            d.s_axi_awvalid=d.s_axi_wvalid=0;
            tick();
            d.s_axi_awvalid=split<0; d.s_axi_wvalid=split>0;
            tick();
        }
        d.s_axi_awvalid=d.s_axi_wvalid=0;
        tick();
        uint64_t applied=bus.time;
        check(d.s_axi_bvalid && d.s_axi_bresp==resp,"Lite write response");
        if (split) tick();
        d.s_axi_bready=1; tick(); d.s_axi_bready=0;
        return applied;
    }
    uint32_t rd(uint8_t reg,int resp=0,bool hold=false) {
        check(d.s_axi_arready,"Lite read not ready");
        d.s_axi_arvalid=1; d.s_axi_araddr=reg; tick();
        d.s_axi_arvalid=0;
        check(d.s_axi_rvalid && d.s_axi_rresp==resp,"Lite read response");
        uint32_t v=d.s_axi_rdata;
        if (hold) { tick(); tick(); }
        d.s_axi_rready=1; tick(); d.s_axi_rready=0;
        return v;
    }
    void invalid() {
        check(rd(0)==1 && rd(4,0,true)==0x43414d31,"reset or ID");
        wr(0x10,0xffffffff,1); wr(0x10,0x12345678,-1,0,5);
        check(rd(0x10)==0xff34ff78,"byte write");
        rd(0x48,2); wr(0x04,0,0,2);
        wr(0,1); check(rd(0)==7 && rd(0x30)==0,"invalid command");
        wr(0x20,(8u<<16)+12); wr(0x24,(4u<<16)+8); wr(0x28,(1u<<16)+4);
        wr(0,1); check(rd(0)==7,"unaligned buffer");
        wr(0x10,SRC);
        for (uint32_t bad : {0u, 0x00040006u, 0x0004000cu, 0x01690008u, 0x00040284u}) {
            wr(0x24,bad); wr(0,1); check(rd(0)==7,"invalid dimensions");
        }
        std::cout<<"PASS control reset, byte strobes, split AW/W, held responses, invalid geometry and alignment\n";
    }
    uint64_t last_start=0;
    void execute(const Case &c,const std::string &mode,std::ostream &log,uint32_t seed,
                 bool repeat=false) {
        bus.begin(c,mode,seed);
        if (!repeat) {
            wr(0x10,SRC,-1); wr(0x14,MID,1); wr(0x18,MAP); wr(0x1c,DST);
            wr(0x20,c.iw+(c.ih<<16)); wr(0x24,c.rw+(c.rh<<16)); wr(0x28,c.ow+(c.oh<<16));
        }
        uint64_t start=wr(0,1);
        auto period=repeat ? start-last_start : 0;
        last_start=start;
        if (!repeat) {
            wr(0x10,SRC+64,1,2);
            wr(0,1,-1,2);
            check(rd(0x10)==SRC,"busy config changed");
        }
        for (;;) {
            uint64_t before=bus.time;
            uint32_t s=rd(0);
            bool complete=bus.last_b && before>=bus.last_b;
            if (bool(s&2)!=complete || bool(s&1)!=complete)
                throw std::runtime_error("DONE/IDLE not aligned with last B response");
            if (complete) {
                check(bool(s&4)==(mode=="read_error" || mode=="write_error"),"sticky error");
                break;
            }
            if (bus.time-start>12000000) {
                std::cerr<<"timeout "<<c.name<<" read="<<bus.nsrc<<","<<bus.nmap
                         <<" written="<<bus.nmid<<","<<bus.nout<<" status="<<s<<"\n";
                throw std::runtime_error("watchdog timeout");
            }
        }
        uint32_t total=rd(0x30),p1=rd(0x34),p2=rd(0x38),r=rd(0x3c),o=rd(0x40),stall=rd(0x44);
        check(total==bus.last_b-start && total>p1+p2,"cycle accounting");
        check(total-p1-p2==unsigned(1+std::max(c.iw+5*c.rw,c.ih+5*c.rh)),"schedule length");
        check(bus.nsrc==c.input.size() && bus.nmap==c.map.size() &&
              bus.nmid==c.mid.size() && bus.nout==c.out.size() &&
              r==c.mid.size() && o==c.out.size(),"exact counts");
        check(bus.mid_b && bus.first_map>bus.mid_b && bus.first_map>bus.last_input &&
              bus.last_b>bus.first_map && !bus.rc && !bus.pending,"transaction order");
        if (mode=="stress" && (c.name=="full_lens" || c.name=="near_unity"))
            check(stall>0 && bus.early_w>0 && bus.wwait>0,"stress coverage");
        if (c.name=="large_stride") check(bus.mid_b<bus.last_input,"early-drain coverage");
        if (c.name=="full_lens" && mode=="clean") {
            check(bus.overlap1 && bus.overlap2 && bus.longest==16,"overlap or stream rate");
            std::ofstream f(result_dir+"/lens_rtl.bin",std::ios::binary);
            std::ofstream g(result_dir+"/lens_mid.bin",std::ios::binary);
            check(bool(g.write(reinterpret_cast<const char*>(bus.mid.data()),bus.mid.size())),
                  "saving intermediate");
            check(bool(f.write(reinterpret_cast<const char*>(bus.out.data()),bus.out.size())),
                  "saving example");
        }
        compare(c.name+" RTL intermediate",c.mid,bus.mid.data());
        compare(c.name+" RTL output",c.out,bus.out.data());
        log<<c.name<<','<<mode<<','<<seed<<','<<c.iw<<','<<c.ih<<','<<c.rw<<','<<c.rh<<','
           <<c.ow<<','<<c.oh<<','<<bus.nsrc<<','<<bus.nmap<<','<<r<<','<<o<<",0,"
           <<total-p1-p2<<','<<p1<<','<<p2<<','<<total<<','<<period<<','<<stall<<','
           <<bus.read_bursts<<','<<bus.write_bursts<<','<<bus.overlap1<<','<<bus.overlap2<<','
           <<bus.longest<<','<<bus.rwait<<','<<bus.wwait<<','<<bus.early_w<<','
           <<bus.last_input-start<<','<<bus.mid_b-start<<','<<bus.first_map-start<<','
           <<bus.last_b-start<<','<<(mode=="read_error" || mode=="write_error")<<",PASS\n";
        std::cout<<"PASS "<<c.name<<" "<<mode<<" mid="<<r<<" out="<<o
                 <<" cycles="<<total<<" stalls="<<stall<<" mismatches=0\n";
        bus.c=nullptr;
    }
};
}
int main(int argc,char **argv) {
    Verilated::commandArgs(argc,argv);
    try {
        std::string dir=argc>1 ? argv[1] : "build/vectors";
        if (argc>2) result_dir=argv[2];
        std::ofstream log(result_dir+"/rtl.csv");
        check(bool(log),"CSV open failed");
        log<<"case,profile,seed,iw,ih,rw,rh,ow,oh,input_bytes,map_bytes,mid_bytes,out_bytes,"
              "mismatches,setup,resize,rectify,cycles,start_period,full_cycles,ar,aw,"
              "rw_same_cycle_p1,rw_same_cycle_p2,map_peak_run,r_blocked,w_blocked,w_before_aw,"
              "last_input,mid_response,first_map_request,final_response,expected_error,result\n";
        Driver host;
        host.invalid();
        uint32_t seed=4523;
        for (Case c:cases(dir)) {
            c.load(dir);
            std::string mode=c.name.find("full_")==0 ? "clean" : "gaps";
            host.execute(c,mode,log,++seed);
            if (c.name=="noninteger") {
                host.execute(c,"read_error",log,++seed);
                host.execute(c,"write_error",log,++seed);
                host.execute(c,"clean",log,++seed);
            }
            if (c.name=="full_lens") {
                host.execute(c,"clean",log,++seed,true);
                host.execute(c,"clean",log,++seed,true);
                host.execute(c,"gaps",log,++seed);
                host.execute(c,"stress",log,++seed);
            }
            if (c.name=="full_shuffle" || c.name=="near_unity")
                host.execute(c,"stress",log,++seed);
        }
        check(log.good(),"CSV write failed");
        host.d.final();
        std::cout<<"PASS "<<seed-4523<<" RTL jobs, both barriers, counters and bus assertions\n";
        return 0;
    } catch (const std::exception &e) {
        std::cerr<<"FAIL "<<e.what()<<"\n";
        return 1;
    }
}
