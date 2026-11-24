CXX      ?= g++
CXXFLAGS ?= -O2 -std=c++20 -Wall -Wextra

all: build/tests build/bench

build:
	mkdir -p build

build/tests: src/test.cpp src/sort.h src/kill.h | build
	$(CXX) $(CXXFLAGS) -o $@ src/test.cpp

build/bench: src/benchmark.cpp src/sort.h src/kill.h | build
	$(CXX) $(CXXFLAGS) -o $@ src/benchmark.cpp

test: build/tests
	./build/tests

run: build/bench
	./build/bench > results/results.csv

clean:
	rm -rf build

.PHONY: all test run clean
