#!/bin/sh
# setup.sh: gets all the tools and the programs in functions/sources.txt, once. The only part that needs the network.
# Building AnTT takes longest.
cd "$(dirname "$0")" && set -e
sh ../functions/get.sh
for i in chip lean antt; do docker build -t ontime-$i $i; done
sh antt/fetch.sh
sh antt/build.sh
echo "Ready. Now: sh check.sh, or sh find.sh for your own function"
