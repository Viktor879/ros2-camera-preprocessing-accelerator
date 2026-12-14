// Baseline with the four original PS buffers and an indexed DDR remap.
#include "camera.hpp"

typedef hls::stream<uint8_t> Pixels;
typedef hls::stream<uint32_t> Maps;

static uint8_t blend(uint8_t p, uint8_t q, uint8_t r, uint8_t s,
                     unsigned a, unsigned b) {
#pragma HLS INLINE
    const uint16_t top = (32-a)*p + a*q;
    const uint16_t bot = (32-a)*r + a*s;
    const uint32_t sum = (32-b)*top + b*bot;
    return uint8_t((sum + 512) >> 10);
}

template<typename T>
static void load(const T *src, hls::stream<T> &fifo, int n) {
#pragma HLS INLINE off
    for (int i=0; i<n; ++i) {
#pragma HLS PIPELINE II=1
        fifo.write(src[i]);
    }
}
static void store(Pixels &fifo, uint8_t *dst, int n) {
#pragma HLS INLINE off
    for (int i=0; i<n; ++i) {
#pragma HLS PIPELINE II=1
        dst[i]=fifo.read();
    }
}

// Marker at the RIGHT (or bottom) end of a 2x2 window.
// Strict downscaling makes all such windows available, even the final one.
template<int MAX>
static void markers(int src, int dst, int8_t tags[MAX]) {
    int j=0;
    tags[0]=-1;
    for (int i=1; i<src; ++i) {
        const int d=j*src - (i-1)*dst;
        if (d<dst) {
            tags[i]=int8_t((32*d)/dst);
            ++j;
        } else tags[i]=-1;
    }
}

static void resize_stream(Pixels &input, Pixels &out,
                          int iw, int ih, int rw, int rh) {
#pragma HLS INLINE off
    int8_t xs[1280],ys[720];
    markers<1280>(iw,rw,xs);
    markers<720>(ih,rh,ys);
    uint8_t line[1280];
#pragma HLS BIND_STORAGE variable=line type=ram_s2p impl=bram
    for (int y=0; y<ih; ++y) {
        uint8_t tl=0,bl=0;
        const int b=ys[y];
        for (int x=0; x<iw; ++x) {
#pragma HLS PIPELINE II=1
            const uint8_t br=input.read();
            const uint8_t tr=y ? line[x] : uint8_t(0);
            line[x]=br;
            const int a=xs[x];
            if (a>=0 && b>=0) out.write(blend(tl,tr,bl,br,a,b));
            tl=tr;
            bl=br;
        }
    }
}

void resize_pass(const uint8_t *frame, uint8_t *mid,
                 int iw, int ih, int rw, int rh) {
#pragma HLS INLINE off
#pragma HLS DATAFLOW
    Pixels in, out;
#pragma HLS STREAM variable=in depth=64
#pragma HLS STREAM variable=out depth=64
    load(frame,in,iw*ih);
    resize_stream(in,out,iw,ih,rw,rh);
    store(out,mid,rw*rh);
#ifdef HOST_SIM
    if (!in.empty() || !out.empty()) throw std::runtime_error("resize token count");
#endif
}

static unsigned coord(uint32_t bits, int n) {
#pragma HLS INLINE
    unsigned raw=bits & 65535;
    unsigned limit=unsigned(n-1)*32;
    return raw & 32768 ? 0 : raw>limit ? limit : raw;
}

static void indexed_remap(const uint8_t *mid, Maps &in, Pixels &out,
                          int w, int h, int count) {
#pragma HLS INLINE off
    for (int i=0; i<count; ++i) {
        // Four accesses share one AXI master. No II=1 claim for this loop.
        uint32_t word=in.read();
        unsigned u=coord(word,w), v=coord(word>>16,h);
        int x=u>>5, y=v>>5;
        int x1=x+1<w ? x+1 : x;
        int y1=y+1<h ? y+1 : y;
        int t=y*w, b=y1*w;
        out.write(blend(mid[t+x],mid[t+x1],mid[b+x],mid[b+x1],u&31,v&31));
    }
}

void rectify_pass(const uint8_t *mid, const uint32_t *map, uint8_t *result,
                  int rw, int rh, int count) {
#pragma HLS INLINE off
#pragma HLS DATAFLOW
    Maps coords;
    Pixels out;
#pragma HLS STREAM variable=coords depth=32
#pragma HLS STREAM variable=out depth=64
    load(map,coords,count);
    indexed_remap(mid,coords,out,rw,rh,count);
    store(out,result,count);
#ifdef HOST_SIM
    if (!coords.empty() || !out.empty()) throw std::runtime_error("remap token count");
#endif
}

extern "C" int camera_hls(const uint8_t *frame, uint8_t *mid,
                          const uint32_t *map, uint8_t *result,
                          int iw, int ih, int rw, int rh, int ow, int oh) {
#pragma HLS INTERFACE m_axi port=frame offset=slave bundle=input_mem depth=921600 max_read_burst_length=64
#pragma HLS INTERFACE m_axi port=mid offset=slave bundle=work_mem depth=230400 max_write_burst_length=64
#pragma HLS INTERFACE m_axi port=map offset=slave bundle=map_mem depth=230400 max_read_burst_length=16
#pragma HLS INTERFACE m_axi port=result offset=slave bundle=output_mem depth=230400 max_write_burst_length=64
#pragma HLS INTERFACE s_axilite port=frame bundle=control
#pragma HLS INTERFACE s_axilite port=mid bundle=control
#pragma HLS INTERFACE s_axilite port=map bundle=control
#pragma HLS INTERFACE s_axilite port=result bundle=control
#pragma HLS INTERFACE s_axilite port=iw bundle=control
#pragma HLS INTERFACE s_axilite port=ih bundle=control
#pragma HLS INTERFACE s_axilite port=rw bundle=control
#pragma HLS INTERFACE s_axilite port=rh bundle=control
#pragma HLS INTERFACE s_axilite port=ow bundle=control
#pragma HLS INTERFACE s_axilite port=oh bundle=control
#pragma HLS INTERFACE s_axilite port=return bundle=control
    if (iw>1280 || ih>720 || rw<4 || rh<1 || rw>640 || rh>360 ||
        ow<4 || ow>640 || oh<1 || oh>360 || iw<=rw || ih<=rh ||
        ((iw|rw|ow)&3)) return 1;
    // Deliberately sequential: rectify addresses can name the last resized row.
    resize_pass(frame,mid,iw,ih,rw,rh);
    rectify_pass(mid,map,result,rw,rh,ow*oh);
    return 0;
}
