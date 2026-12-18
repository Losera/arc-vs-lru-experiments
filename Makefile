# Deterministic verification suite (verify/). The simulator's own targets live in
# experiments/Makefile (`make -C experiments check`).
CXX ?= c++
CC ?= cc
CXXFLAGS ?= -std=c++17 -O2 -Wall -Wextra -Wpedantic
S1 ?= $(HOME)/.cache/cs375/S1.lis.zst
LCS_DIR ?= $(HOME)/.cache/arc-vs-lru/libCacheSim
BIN := verify/out/scratch/bin
LCS_LIB := $(LCS_DIR)/_build/liblibCacheSim.a
export S1 LCS_DIR
export PYTHONDONTWRITEBYTECODE = 1

TOOLS := $(BIN)/trace_replay $(BIN)/opt $(BIN)/stackdist $(BIN)/relabel $(BIN)/inclusion \
         $(BIN)/props $(BIN)/divergence $(BIN)/lcs_driver

verify-deterministic: verify-prepare verify-build
	python3 verify/run_all.py

verify-prepare:
	python3 verify/prepare.py

verify-libcachesim:
	bash verify/libcachesim.sh

verify-build: verify-libcachesim $(TOOLS)

$(BIN):
	mkdir -p $@

# trace_replay is built from the unmodified experiments/ sources, into scratch.
$(BIN)/trace_replay: experiments/trace_replay.cpp experiments/cache.hpp | $(BIN)
	$(CXX) $(CXXFLAGS) $< -o $@

# Independent of cache.hpp: opt, stackdist, relabel.
$(BIN)/opt $(BIN)/stackdist $(BIN)/relabel: $(BIN)/%: verify/%.cpp verify/trace_io.hpp | $(BIN)
	$(CXX) $(CXXFLAGS) -Iverify $< -o $@

# Harnesses around cache.hpp: inclusion, props, divergence.
$(BIN)/inclusion $(BIN)/props $(BIN)/divergence: $(BIN)/%: verify/%.cpp verify/trace_io.hpp experiments/cache.hpp | $(BIN)
	$(CXX) $(CXXFLAGS) -Iverify -Iexperiments $< -o $@

$(BIN)/lcs_driver: verify/lcs_driver.c $(LCS_LIB) | $(BIN)
	$(CC) -O2 -std=gnu11 -I$(LCS_DIR)/libCacheSim/include -I$(LCS_DIR)/_build/libCacheSim/include \
	    $$(pkg-config --cflags glib-2.0) $< -o $@ $(LCS_LIB) -lm -ldl $$(pkg-config --libs glib-2.0) -lzstd -lpthread

$(LCS_LIB): verify-libcachesim

d1 d2 d3 d4 d5 d6 d7: verify-prepare verify-build
	python3 verify/run_all.py $(shell echo $@ | tr d D)

verify-clean:
	rm -rf verify/out/scratch

.PHONY: verify-deterministic verify-prepare verify-libcachesim verify-build verify-clean d1 d2 d3 d4 d5 d6 d7
