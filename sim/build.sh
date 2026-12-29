#!/bin/sh
# Builds the simulated chip from the flat block that formal/prep.sh made (the same one that
# the proofs use). Runs in the container ontime-chip: /p is the project, /b the build folder.
set -e
rm -rf /tmp/obj; cd /b
verilator --cc --exe --build -j 3 -O3 --x-assign 0 --x-initial 0 --top-module chip -Wno-fatal -Wno-lint -Wno-style \
	-CFLAGS "-O2 -std=c++17" -Mdir /tmp/obj /b/f/chip_flat.v /p/sim/main.cpp > /b/build.log 2>&1 || { tail -20 /b/build.log; exit 1; }
cp /tmp/obj/Vchip /b/chip
echo built
