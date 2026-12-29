#!/bin/sh
# antt.sh <command...>: runs AnTT, Rattle's proof checker, on antt/, in a sealed container.
# docker/setup.sh has built it from Anthropic's source. No network.
# TOOL=antt-core runs its second checker; CACHE names the folder in build/ for what is checked already,
# DIR another project than antt/, such as functions/.
P=$(cd "$(dirname "$0")" && { pwd -W 2> /dev/null || pwd; })     # pwd -W: the Windows path, in Git Bash
umask 0; mkdir -p "$P/build/${CACHE:-antt}"     # the container works as another user
MSYS_NO_PATHCONV=1 docker run --rm --network none --cpus "${CPUS:-3}" -m "${MEM:-5g}" -v antt-src:/w:ro -v "$P:/p:ro" -v "$P/build:/b" \
  -e ANTT_CACHE_DIR="/b/${CACHE:-antt}" -w "/p/${DIR:-antt}" ontime-antt \
  sh -c 'umask 0; exec "$0" "$@"' "/w/rattle/antt/target/release/${TOOL:-antt}" "$@"
