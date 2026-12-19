# Run all targets from the repository root. Outputs go under build/ by default.
SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
PYTHON ?= python3
CXX ?= c++
VITIS_RUN ?= vitis-run
VIVADO ?= vivado
COSIM_CASE ?= noninteger
PART ?= xc7z020clg484-1
PERIOD_NS ?= 10.0
export PYTHON CXX COSIM_CASE PART PERIOD_NS

.PHONY: all quick unit vectors native rtl compact synth synth-compact test reproduce evidence demo clean csim hls cosim export route route-evidence
all: test
build:
	mkdir -p build
unit: | build
	$(PYTHON) -m unittest discover -s tb -v 2>&1 | tee build/unit.txt
vectors: | build
	$(PYTHON) model/vectors.py
build/baseline: src/hls/camera.cpp src/hls/camera.hpp tb/hls_tb.cpp tb/cases.hpp | build
	$(CXX) -std=c++14 -O2 -Wall -Wextra -Wno-unknown-pragmas -DHOST_SIM -Isrc/hls tb/hls_tb.cpp src/hls/camera.cpp -o $@
native: vectors build/baseline
	build/baseline build/vectors | tee build/native.txt
quick: unit native
rtl: vectors
	bash flow/verilate.sh
	build/obj/Vcamera_top build/vectors build | tee build/rtl.txt
compact: vectors
	bash flow/verilate.sh compact
	build/compact/obj/Vcamera_top build/vectors build/compact | tee build/compact/rtl.txt
synth: | build
	bash flow/synth.sh
synth-compact: | build
	bash flow/synth.sh compact
test: quick rtl
demo: rtl
	$(PYTHON) flow/demo.py
reproduce: test axes bank compact synth synth-compact demo
	$(PYTHON) flow/report.py
evidence: reproduce
	$(PYTHON) flow/report.py --save
csim hls cosim export: vectors
	mkdir -p build/vitis
	cd build/vitis && HLS_STAGE=$(if $(filter hls,$@),synth,$@) $(VITIS_RUN) --mode hls --tcl ../../flow/hls.tcl
.PHONY: registered-evidence
route route-evidence registered-evidence: | build
	$(PYTHON) flow/route_report.py --vivado "$(VIVADO)" $(if $(filter registered-evidence,$@),--registered) $(if $(filter %-evidence,$@),--publish)
clean:
	rm -rf build

.PHONY: verify
verify:
	$(PYTHON) flow/verify.py

.PHONY: axes
axes: | build
	bash flow/axes.sh

.PHONY: bank
bank: | build
	@v="$${VERILATOR:-verilator}"; if ! command -v "$$v" >/dev/null; then v=verilator-cli; fi; \
	"$$v" --cc --exe --top-module pixel_bank --Mdir build/bank -CFLAGS "-std=c++17 -O2" src/rtl/rectify_banks.sv "$(CURDIR)/tb/bank_tb.cpp"
	$(MAKE) -C build/bank -f Vpixel_bank.mk -j2 CXX="$(CXX)" LINK="$(CXX)" PYTHON3="$(PYTHON)"
	build/bank/Vpixel_bank | tee build/bank.txt
