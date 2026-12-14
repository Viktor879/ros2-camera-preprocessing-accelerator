#pragma once
#include <algorithm>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>
#include <cstdint>
#include <string>
#include <sstream>

typedef std::vector<uint8_t> Bytes;
static void check(bool ok, const std::string &message) {
    if (!ok) throw std::runtime_error(message);
}
static Bytes load_bytes(const std::string &path, size_t n) {
    std::ifstream f(path, std::ios::binary);
    Bytes v(n);
    check(bool(f.read(reinterpret_cast<char*>(v.data()),n)) && f.peek()==EOF,
          "wrong or missing vector: "+path);
    return v;
}
static uint32_t get32(const uint8_t *a) {
    return uint32_t(a[0]) | (uint32_t(a[1])<<8) | (uint32_t(a[2])<<16) | (uint32_t(a[3])<<24);
}
struct Case {
    std::string name;
    int iw,ih,rw,rh,ow,oh;
    Bytes input,map,mid,out;
    void load(const std::string &dir) {
        std::string d=dir+"/"+name+"/";
        input=load_bytes(d+"input.bin",iw*ih);
        map=load_bytes(d+"map.bin",4*ow*oh);
        mid=load_bytes(d+"resized.bin",rw*rh);
        out=load_bytes(d+"output.bin",ow*oh);
    }
};
static std::vector<Case> cases(const std::string &dir) {
    std::ifstream f(dir+"/manifest.txt");
    check(bool(f),"missing manifest, generate vectors first");
    Case t;
    std::vector<Case> list;
    while (f >> t.name >> t.iw >> t.ih >> t.rw >> t.rh >> t.ow >> t.oh) list.push_back(t);
    check(!list.empty() && f.eof(), "bad manifest");
    return list;
}
static void compare(const std::string &label,const Bytes &exp,const uint8_t *got) {
    for (size_t i=0;i<exp.size();++i) if (got[i]!=exp[i]) {
        std::ostringstream msg;
        msg << label << " byte " << i << " expected " << int(exp[i]) << " got " << int(got[i]);
        throw std::runtime_error(msg.str());
    }
}
