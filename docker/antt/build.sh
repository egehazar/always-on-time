#!/bin/sh
# build.sh: builds AnTT without a network from what fetch.sh brought. Anthropic's own settings, except: no
# link-time optimisation and more pieces, so that 7 GB of memory are enough. (Their overflow checks, which
# keep the checker sound, stay on.) `FULL=1 sh build.sh` uses their settings unchanged.
S="-e CARGO_PROFILE_RELEASE_LTO=off -e CARGO_PROFILE_RELEASE_CODEGEN_UNITS=8"; [ -n "$FULL" ] && S=""
MSYS_NO_PATHCONV=1 docker run --rm --network none --cpus "${CPUS:-3}" -m "${MEM:-7g}" -v antt-src:/w -w /w/rattle/antt \
  -e RUSTUP_HOME=/w/rustup -e CARGO_HOME=/w/cargo $S ontime-antt \
  cargo build --release --offline --locked -j "${CPUS:-3}" -p antt -p antt-core
