# Lean 4.36.0.
FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates zstd git \
    && rm -rf /var/lib/apt/lists/*
RUN useradd -m w && mkdir -p /work && chown w /work
USER w
WORKDIR /work
ENV PATH=/home/w/.elan/bin:/usr/local/bin:/usr/bin:/bin
RUN curl -sSfL https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh | sh -s -- -y --default-toolchain leanprover/lean4:v4.36.0 \
    && lean --version
