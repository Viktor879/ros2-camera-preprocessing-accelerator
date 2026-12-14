#!/usr/bin/env bash
set -eu
v=${VERILATOR:-verilator}
if [ "$v" = verilator ] && ! command -v verilator >/dev/null; then v=verilator-cli; fi
for n in 1280 720; do
    if [ "$n" = 1280 ]; then aw=11; else aw=10; fi
    obj=build/axis$n
    mkdir -p "$obj"
    "$v" --cc --exe --top-module axis_marks --Mdir "$obj" -GAW=$aw -GDEPTH=$n \
        -CFLAGS "-std=c++17 -O3 -DMAXIMUM=$n" src/rtl/axis_marks.sv "$PWD/tb/axis_tb.cpp"
    make -C "$obj" -f Vaxis_marks.mk -j"${JOBS:-4}" \
        CXX="${CXX:-c++}" LINK="${CXX:-c++}" AR="${AR:-ar}" PYTHON3="${PYTHON:-python3}"
    "$obj/Vaxis_marks" > "$obj/result.txt"
done
cat build/axis1280/result.txt build/axis720/result.txt | tee build/axes.txt
