// Address aliasing, one-cycle response and output retention at all page edges.
#include "Vpixel_bank.h"
#include <cstdint>
#include <iostream>
#include <stdexcept>

int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    Vpixel_bank d;
    constexpr int depth = 57600;
    int expect = -1, reads = 0, holds = 0;
    auto cycle = [&](int addr, int data, bool write, bool read) {
        d.addr = addr;
        d.data = data;
        d.we = write;
        d.re = read;
        d.clk = 0; d.eval();
        if (expect >= 0 && d.q != expect) throw std::runtime_error("asynchronous output change");
        d.clk = 1; d.eval();
        if (read) { expect = data; ++reads; }
        else if (expect >= 0) ++holds;
        if (expect >= 0 && d.q != expect) {
            std::cerr << "addr=" << addr << " got=" << int(d.q) << " expected=" << expect << "\n";
            throw std::runtime_error("bank mismatch");
        }
    };
    // Together, the low and high bytes identify each address uniquely.
    for (int shift : {0, 8}) {
        auto pattern = [=](int addr) { return ((addr >> shift) ^ 0xa5) & 255; };
        for (int a=0; a<depth; ++a) cycle(a,pattern(a),true,false);
        // Step 32771 is coprime to 57600. Visit each address once per round.
        int a = 0;
        for (int k=0; k<depth; ++k) {
            cycle(a,pattern(a),false,true);
            if ((k & 3)==0) cycle(depth-1-a,0,false,false);
            a = (a + 32771) % depth;
        }
        for (int edge : {32768,49152,57344}) {
            for (int delta : {-1,0,1,-1,1,0}) cycle(edge+delta,pattern(edge+delta),false,true);
        }
        cycle(57599,pattern(57599),false,true);
        cycle(0,pattern(0),false,true);
    }
    d.final();
    std::cout << "PASS addresses=57600 reads=" << reads << " hold_checks=" << holds
              << " mismatches=0\n";
}
