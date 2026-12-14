#include "camera.hpp"
#include "cases.hpp"
int main(int argc,char **argv) {
    try {
        std::string dir=argc>=2 ? argv[1] : "build/vectors";
        std::string select=argc>=3 ? argv[2] : "all";
        size_t n=0,r=0,o=0;
        for (Case c : cases(dir)) {
            if (select!="all" && c.name!=select) continue;
            c.load(dir);
            // Fixed-capacity arrays also cover the full m_axi depths during Vitis cosim.
            Bytes x(921600),m(230400,0xab),z(230400,0xcd);
            std::vector<uint32_t> map(230400);
            std::copy(c.input.begin(),c.input.end(),x.begin());
            for (size_t j=0;j<c.out.size();++j) map[j]=get32(&c.map[4*j]);
#ifdef HOST_SIM
            resize_pass(x.data(),m.data(),c.iw,c.ih,c.rw,c.rh);
            compare(c.name+" standalone resize",c.mid,m.data());
            rectify_pass(c.mid.data(),map.data(),z.data(),c.rw,c.rh,c.ow*c.oh);
            compare(c.name+" standalone rectify",c.out,z.data());
            // Any missing write in the integrated run is guaranteed to differ.
            for (size_t j=0;j<c.mid.size();++j) m[j]=~c.mid[j];
            for (size_t j=0;j<c.out.size();++j) z[j]=~c.out[j];
#endif
            int rc=camera_hls(x.data(),m.data(),map.data(),z.data(),
                              c.iw,c.ih,c.rw,c.rh,c.ow,c.oh);
            check(rc==0,"configuration rejected");
            compare(c.name+" pass1",c.mid,m.data());
            compare(c.name+" pass2",c.out,z.data());
#ifdef HOST_SIM
            check(std::all_of(m.begin()+c.mid.size(),m.end(),[](uint8_t a){return a==0xab;}),
                  "intermediate overrun");
            check(std::all_of(z.begin()+c.out.size(),z.end(),[](uint8_t a){return a==0xcd;}),
                  "output overrun");
#endif
            ++n; r+=c.mid.size(); o+=c.out.size();
            std::cout << "PASS " << c.name << " resized=" << c.mid.size()
                      << " output=" << c.out.size() << " mismatches=0\n";
        }
        check(n!=0,"no cases selected");
#ifdef HOST_SIM
        check(camera_hls(nullptr,nullptr,nullptr,nullptr,8,2,8,1,4,1)==1,"bad size");
        std::cout << "Standalone stages, FIFO counts, sentinels and invalid dimensions PASS\n";
#endif
        std::cout << "PASS frames=" << n << " resized=" << r << " output=" << o
                  << " mismatches=0\n";
        return 0;
    } catch (const std::exception &e) {
        std::cerr << "FAIL: " << e.what() << '\n';
        return 1;
    }
}
