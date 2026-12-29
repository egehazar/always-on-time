#!/bin/sh
# How long may the current sensor keep the processor waiting? See crossing.cpp. Runs in the container ontime-chip.
set -e
cd /p/check/crossing
verilator --cc --exe --build -O3 --top-module hazard3_apb_async_bridge -Wno-fatal -Wno-lint -CFLAGS "-O2 -std=c++17" -Mdir /tmp/crossing \
  hazard3_apb_async_bridge.v hazard3_sync_1bit.v /p/check/crossing/crossing.cpp > /b/crossing.log 2>&1 || { tail -20 /b/crossing.log; exit 1; }
/tmp/crossing/Vhazard3_apb_async_bridge
