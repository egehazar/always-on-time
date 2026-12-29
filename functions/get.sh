#!/bin/sh
# get.sh: downloads the programs whose time is proved here, as their authors published them, to build/source/:
# each file in one fixed version. Needs the network, once. build.sh compares them with the checksums in sources.txt.
cd "$(dirname "$0")/.." && umask 0 && mkdir -p build/source
awk '{ print "url = \"" $3 "\"\noutput = \"build/source/" $2 "\"" }' functions/sources.txt > build/source/curl.txt
curl -sSf --retry 3 --create-dirs --parallel --parallel-max 8 -K build/source/curl.txt && chmod -R a+rX build/source     # the container works as another user
