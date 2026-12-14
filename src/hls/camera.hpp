#pragma once
#include <stdint.h>
// Portable co-development mode is selected explicitly in the native Make target.
// Vitis uses its own blocking streams in C simulation and in hardware.
#ifdef HOST_SIM
#include <deque>
#include <stdexcept>
namespace hls {
template<typename T> class stream {
    std::deque<T> data;
public:
    void write(T t) { data.push_back(t); }
    T read() {
        if (data.empty()) throw std::underflow_error("FIFO underflow");
        T t = data.front(); data.pop_front(); return t;
    }
    bool empty() const { return data.empty(); }
};
}
#else
#include <hls_stream.h>
#endif

void resize_pass(const uint8_t *frame, uint8_t *mid,
                 int iw, int ih, int rw, int rh);
void rectify_pass(const uint8_t *mid, const uint32_t *map, uint8_t *result,
                  int rw, int rh, int count);
extern "C" int camera_hls(const uint8_t *frame, uint8_t *mid,
                          const uint32_t *map, uint8_t *result,
                          int iw, int ih, int rw, int rh, int ow, int oh);
