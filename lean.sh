#!/bin/sh
# lean.sh <command...>: runs a command in the sealed Lean container, in a copy of lean/ that is kept
# in build/lean, so that nothing is written into the sources. No network.
P=$(cd "$(dirname "$0")" && { pwd -W 2> /dev/null || pwd; })     # pwd -W: the Windows path, in Git Bash
umask 0; mkdir -p "$P/build/lean"     # the container works as another user
MSYS_NO_PATHCONV=1 docker run --rm --network none --cpus "${CPUS:-4}" -m "${MEM:-5g}" -v "$P:/p:ro" -v "$P/build:/b" -w /b/lean ontime-lean \
  sh -c 'umask 0; cp -ru /p/lean/. /b/lean/ && exec "$@"' sh "$@"
