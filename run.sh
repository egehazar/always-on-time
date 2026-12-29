#!/bin/sh
# run.sh <command...>: runs a command in the sealed container. No network, 4 processors, 5 GB.
P=$(cd "$(dirname "$0")" && { pwd -W 2> /dev/null || pwd; })     # pwd -W: the Windows path, in Git Bash
umask 0; mkdir -p "$P/build"     # the container works as another user
MSYS_NO_PATHCONV=1 docker run --rm --network none --cpus "${CPUS:-4}" -m "${MEM:-5g}" -v "$P:/p:ro" -v "$P/build:/b" -w /b ontime-chip \
  sh -c 'umask 0; exec "$@"' sh "$@"
