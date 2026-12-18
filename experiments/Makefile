CXX ?= c++
CXXFLAGS ?= -std=c++17 -O2 -Wall -Wextra -Wpedantic
OUT ?= rerun
S1 ?= $(HOME)/.cache/cs375/S1.lis.zst
export PYTHONDONTWRITEBYTECODE = 1
BINS = experiment study test trace_replay

all: $(BINS)
$(BINS): %: %.cpp cache.hpp
	$(CXX) $(CXXFLAGS) $< -o $@
test: reference.hpp

check: test study trace_replay
	./test
	python3 test_trace.py
	./study | python3 analyze.py --check-study

check-out:
	@test "$$(realpath -m "$(OUT)")" != "$$(realpath measured)" || { echo 'Choose a separate OUT directory'; exit 1; }

replay: all check-out
	./test
	mkdir -p "$(OUT)"
	./study > "$(OUT)/events.csv"
	./experiment > "$(OUT)/baseline.csv"
	python3 analyze.py "$(OUT)"
	cmp measured/events.csv "$(OUT)/events.csv"
	cmp measured/summary.csv "$(OUT)/summary.csv"

fetch-s1:
	python3 s1.py fetch "$(S1)"

verify-s1:
	python3 s1.py verify "$(S1)"

replay-s1: check-out
	$(MAKE) -B trace_replay
	BUILD_CXX="$$($(CXX) --version | head -1)" BUILD_FLAGS="$(CXXFLAGS)" python3 s1.py replay "$(S1)" --out "$(OUT)"

figures: check-out
	python3 plot.py "$(OUT)"

verify-all: check
	$(MAKE) replay
	$(MAKE) replay-s1
	cmp measured/s1-windows.csv "$(OUT)/s1-windows.csv"
	cmp measured/s1-summary.csv "$(OUT)/s1-summary.csv"
	$(MAKE) figures

package: check check-out
	python3 package.py "$(OUT)"

clean:
	rm -f $(BINS)

.PHONY: all check check-out replay fetch-s1 verify-s1 replay-s1 figures verify-all package clean
