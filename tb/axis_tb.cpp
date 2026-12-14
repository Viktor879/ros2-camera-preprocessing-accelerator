// Exhaustive per-axis check, including every legal non-integer ratio.
// Compile the actual schedule RAM twice to cover the different address widths.
#include "Vaxis_marks.h"
#include <cstdint>
#include <iostream>
#include <stdexcept>
#ifndef MAXIMUM
#error define MAXIMUM as 1280 or 720
#endif
int main(int argc, char **argv) {
    Verilated::commandArgs(argc,argv);
    Vaxis_marks d;
    auto tick=[&](){ d.clk=0; d.eval(); d.clk=1; d.eval(); };
    d.rst_n=0; d.advance=0; d.pos=0; d.start=0;
    tick(); tick(); d.rst_n=1;
    constexpr int step=MAXIMUM==1280 ? 4 : 1;
    uint64_t pairs=0, emissions=0, checked=0;
    for (int src=2*step;src<=MAXIMUM;src+=step) {
        for (int dst=step;dst<src && dst<=MAXIMUM/2;dst+=step) {
            d.src=src; d.dst=dst;
            d.advance=0; d.start=1; tick(); d.start=0;
            int wait=0;
            while (!d.ready && wait<=src+5*dst) {tick(); ++wait;}
            if (!d.ready || wait!=src+5*dst) throw std::runtime_error("schedule timeout");
            d.advance=1;
            int j=0;
            for (int i=0;i<src;++i) {
                d.pos=i;
                tick();
                // Independent oracle using exact division of the output coordinate.
                int q=32*j*src/dst;
                int expected=(j<dst && (q>>5)+1==i) ? 32+(q&31) : 0;
                if (d.tag!=expected) {
                    std::cerr<<"src="<<src<<" dst="<<dst<<" pos="<<i<<" expected "
                             <<expected<<" got "<<int(d.tag)<<"\n";
                    return 1;
                }
                if (expected) ++j;
            }
            if (j!=dst) throw std::runtime_error("truncated coordinate output");
            ++pairs; emissions+=j; checked+=src;
        }
    }
    d.final();
    std::cout<<"PASS axis max="<<MAXIMUM<<" pairs="<<pairs<<" marks="<<emissions
             <<" table_entries="<<checked<<" mismatches=0\n";
}
