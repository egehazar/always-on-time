# Rust and a C compiler, for building and running AnTT without a network.
FROM rust:slim-trixie
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev make python3 git \
    && rm -rf /var/lib/apt/lists/*
