#!/bin/sh
# fetch.sh: downloads AnTT, Rattle's proof assistant, from Anthropic's repository, with the Rust version it
# asks for and its libraries, into the Docker volume `antt-src`. It runs nothing of theirs.
MSYS_NO_PATHCONV=1 docker run --rm -v antt-src:/w -w /w -e RUSTUP_HOME=/w/rustup -e CARGO_HOME=/w/cargo ontime-antt sh -ec '
  if [ ! -d rattle/antt ]; then
    git init -q -b main rattle && cd rattle
    git remote add origin https://github.com/anthropics/rattle
    git sparse-checkout set --no-cone "/antt/*" "!/antt/mathlib/" "/antt/mathlib/README.md" "!/antt/fixtures/" "/LICENSE" "/NOTICE"
    git fetch -q --depth 1 --filter=blob:none origin 3237c1496bb7566637d2bacf51c67d8c984d4e56
    git checkout -q FETCH_HEAD
    cd ..
  fi
  cd rattle/antt && echo "AnTT from Rattle $(git rev-parse --short=12 HEAD)"
  rustup show active-toolchain || rustup toolchain install
  cargo fetch --locked'
