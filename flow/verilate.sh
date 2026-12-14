#!/usr/bin/env bash
set -eu
obj=build/obj
v=${VERILATOR:-verilator}
if [ "$v" = verilator ] && ! command -v verilator >/dev/null; then v=verilator-cli; fi
param=()
if [ "${1:-}" = compact ]; then
    obj=build/compact/obj
    param=(-GSPLIT_BLEND=0)
fi
mkdir -p "$obj"
"$v" --cc --exe --top-module camera_top -Wall "${param[@]}" \
    -Wno-DECLFILENAME -Wno-UNUSEDSIGNAL --Mdir "$obj" \
    -CFLAGS "-std=c++17 -O2" src/rtl/*.sv "$PWD/tb/rtl_tb.cpp"
make -C "$obj" -f Vcamera_top.mk -j"${JOBS:-4}" \
    CXX="${CXX:-c++}" LINK="${CXX:-c++}" AR="${AR:-ar}" PYTHON3="${PYTHON:-python3}"
