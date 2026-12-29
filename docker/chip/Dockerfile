# The tools for the chip: simulator (Verilator 5.032), circuit tools (Yosys 0.52 and ABC),
# RISC-V compiler (GCC 14.2.0) and solvers, all from Debian 13.
FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      verilator yosys g++ make python3 perl ccache ca-certificates \
      gcc-riscv64-unknown-elf binutils-riscv64-unknown-elf z3 boolector \
    && rm -rf /var/lib/apt/lists/*
RUN useradd -m w && mkdir -p /work && chown w /work
USER w
WORKDIR /work
