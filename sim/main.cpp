// Runs a program on the simulated chip and writes one line per finished instruction.
// Memory answers in the next cycle, always. A device may keep a load or store waiting.
//
//   chip <image.bin> <max cycles> [trace.txt] [seed] [most cycles that a device makes it wait] [bus.txt] [more.bin@address ...]
//
// (`-` stands for "none". Each more.bin goes to its address, in hexadecimal; without one, to 0x20070000.)
// (8:64 instead of one number: 8 cycles, and 64 for the current sensor, which has a clock of its own.)
//
// The image is loaded at 0x20080000 (the chip's SRAM8) and execution starts there.
// A store to 0xd0000000 ends the run; the stored value is the exit code.
// A store to 0xd0000004 prints the value; a load from 0xd0000010 gives a random number.
// 0x40000000 to 0x5fffffff are devices: a load gives a random number, a store does nothing, and
// each of them waits for a random number of cycles. The same is true of 0xfffff800 and up, which any
// instruction reaches without a register: there, a program can show what it has computed.
//
// Once a program reads the current sensor (0x400a0004, the chip's ADC), there is a motor as well: the
// current is normal until, at some random moment, it is too high; it stays so until the program
// switches the motor off, pin 3 of 0xd0000010. Later somebody presses the reset button, pin 2 of
// 0xd0000004. At the end of the run, the slowest of all these reactions is printed.
//
// Trace line: cycle, address, code, 1 if fetched as a predicted branch, 1 if it jumped, and the
// cycles since the last line in which a load or store kept everything waiting.
// ("Jumped" means that fetching had to begin elsewhere: not so for a branch back that was predicted.)
// Bus line, also one per finished instruction: address, code, 1 if it jumped, then `-`, or `r` or `w`,
// how many bytes, from or to which address, and the number that the bus carried.

#include "Vchip.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

static const uint32_t BASE = 0x20000000u;
static const uint32_t SIZE = 0x00082000u; // SRAM0..9, 520 kB
static const uint32_t CODE = 0x20080000u;
static std::vector<uint8_t> mem(SIZE + 4, 0);

static uint32_t rd32(uint32_t a) {
	a &= ~3u;
	if (a < BASE || a >= BASE + SIZE) return 0xdeadbeefu;
	uint32_t v;
	memcpy(&v, &mem[a - BASE], 4);
	return v;
}

// Two generators: the numbers a program asks for must not depend on how long it takes.
static uint64_t asked_for = 88172645463325252ull, junk_state = 0x9e3779b97f4a7c15ull;
static uint32_t next(uint64_t &s) { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return (uint32_t)(s >> 16); }
static uint32_t rnd() { return next(asked_for); }
static uint32_t junk() { return next(junk_state); }
static bool device(uint32_t a) { return a >= 0x40000000u && a < 0x60000000u || a >= 0xfffff800u; }
static bool sensor(uint32_t a) { return a >> 15 == 0x400a0000u >> 15; }     // the 32 kB of the ADC's registers

// What the instructions did on the bus, in order. At most one access is under way.
struct Step { uint32_t pc, code; bool jumped; char kind; uint32_t size, addr, value; };
static std::vector<Step> steps;
static int waiting = -1;            // the one in `steps` whose access is not finished
static void write_steps(FILE *f, bool all) {
	const size_t n = waiting >= 0 && !all ? waiting : steps.size();
	for (size_t i = 0; i < n; ++i) {
		const Step &s = steps[i];
		if (s.kind == '-') fprintf(f, "%x %x %d -%c", s.pc, s.code, s.jumped, 10);
		else fprintf(f, "%x %x %d %c %u %x %x%c", s.pc, s.code, s.jumped, s.kind, s.size, s.addr, s.value, 10);
	}
	steps.erase(steps.begin(), steps.begin() + n); if (waiting >= 0) waiting -= (int)n;
}
static uint32_t lanes(uint32_t v, uint32_t a, uint32_t size) {      // the bytes that were asked for
	v >>= 8 * (a & 3); return size == 4 ? v : v & ((1u << 8 * size) - 1);
}

// The motor, its current sensor, and the button.
struct Motor {
	bool there = false, over = false, on = false, button = false;
	uint64_t next = 200, since = 0, slowest = 0, sum = 0, events = 0, last_read = 0, slowest_read = 0, slowest_at = 0;
	uint32_t limit = 1501;     // counts above the middle, 2048: where monitor.c's configuration trips
	uint32_t sensor() { const uint32_t r = junk(); return over ? 2048 + limit + r % (2047 - limit) : 2048 + r % limit; }
	// The value is there at the clock edge that begins cycle `c`.
	void tick(uint64_t c) {
		if (!there) return;
		if (on && !over && c >= next) { over = true; since = c; }
		if (!on && over && c >= next) { over = false; next = c + 50 + junk() % 200; }
		if (!on && !over && c >= next) button = true;
	}
	void pin(bool to, uint64_t c) {       // `c`: the first cycle in which the pin is so
		if (on && !to && over) {
			const uint64_t d = c - since;
			++events; sum += d; if (d > slowest) { slowest = d; slowest_at = c; }
			next = c + 20 + junk() % 100;
		}
		if (!on && to) { button = false; next = c + junk() % 700; }
		on = to;
	}
	void read(uint64_t c) {
		if (there && c - last_read > slowest_read) slowest_read = c - last_read;
		last_read = c; there = true;
	}
} motor;

int main(int argc, char **argv) {
	if (argc < 3) { fprintf(stderr, "usage: chip image.bin max_cycles [trace.txt] [seed]%c", 10); return 2; }
	FILE *f = argv[1][0] == '-' ? nullptr : fopen(argv[1], "rb");
	if (f) {
		size_t n = fread(&mem[CODE - BASE], 1, SIZE - (CODE - BASE), f);
		fclose(f);
		if (n == 0) { fprintf(stderr, "empty image%c", 10); return 2; }
	} else if (argv[1][0] != '-') { fprintf(stderr, "cannot open %s%c", argv[1], 10); return 2; }
	const uint64_t max = strtoull(argv[2], nullptr, 0);
	FILE *trace = argc > 3 && argv[3][0] != '-' ? fopen(argv[3], "w") : nullptr;
	if (argc > 4) asked_for ^= strtoull(argv[4], nullptr, 0) * 0x9e3779b97f4a7c15ull;
	const uint32_t slowest = argc > 5 ? strtoul(argv[5], nullptr, 0) : 0;
	const char *own = argc > 5 ? strchr(argv[5], ':') : nullptr;
	const uint32_t slowest_sensor = own ? strtoul(own + 1, nullptr, 0) : slowest;
	FILE *bus = argc > 6 && argv[6][0] != '-' ? fopen(argv[6], "w") : nullptr;
	for (int i = 7; i < argc; ++i) {
		char *at = strrchr(argv[i], '@'); const uint32_t a = at ? strtoul(at + 1, nullptr, 16) : 0x20070000u;
		if (at) *at = 0;
		f = fopen(argv[i], "rb");
		if (!f || a < BASE || a >= BASE + SIZE || !fread(&mem[a - BASE], 1, BASE + SIZE - a, f)) { fprintf(stderr, "cannot read %s%c", argv[i], 10); return 2; }
		fclose(f);
	}

	Verilated::randReset(0);
	Vchip *top = new Vchip;
	top->clk = 0; top->rst_n = 0; top->irq = 0; top->soft_irq = 0; top->timer_irq = 0;
	top->i_hrdata = 0; top->d_hrdata = 0; top->d_wait = 0;
	top->eval();
	for (int i = 0; i < 4; ++i) { top->clk = 1; top->eval(); top->clk = 0; top->eval(); }
	top->rst_n = 1; top->eval();

	bool pending = false, writes = false; uint32_t addr = 0, size = 0;   // the access under way
	uint32_t left = 0, waited = 0;      // cycles that it still waits; cycles of waiting since the last line
	bool ended = false; uint32_t code = 0; uint64_t cyc = 0;
	for (; cyc < max && !ended; ++cyc) {
		// Everything combinational has settled: look at this cycle.
		const uint32_t pc = top->t_pc;
		if (top->t_trap) { fprintf(stderr, "trap at cycle %llu pc %08x%c", (unsigned long long)cyc, pc, 10); code = 97; break; }
		waited += top->t_data_late;
		const bool finished = !top->t_starved && !top->t_stall;
		if (finished) {
			if (trace) fprintf(trace, "%llu %08x %08x %d %d %u%c", (unsigned long long)cyc, pc, (uint32_t)top->t_code,
				(int)(top->t_predicted & 1), (int)(top->t_jump || top->t_locked), waited, 10);
			waited = 0;
		}
		// The access under way: this is its last cycle, unless it still waits.
		const bool ready = !(pending && left);
		if (pending && ready && writes) {
			const uint32_t w_addr = addr, w_size = size;
			const uint32_t v = top->d_hwdata;
			if (bus) { steps[waiting].value = lanes(v, w_addr, 1u << w_size); waiting = -1; }
			if (w_addr == 0xd0000000u) { ended = true; code = v; }
			else if (w_addr == 0xd0000004u) printf("%u%c", v, 10);
			else if (w_addr == 0xd0000010u) motor.pin(v >> 3 & 1, cyc + 1);
			else if (w_addr >= BASE && w_addr < BASE + SIZE) {
				for (uint32_t b = 0; b < (1u << w_size); ++b) {
					const uint32_t a = w_addr + b;
					mem[a - BASE] = (uint8_t)(v >> (8 * (a & 3)));
				}
			} else if (!device(w_addr)) { fprintf(stderr, "store outside memory: %08x at pc %08x%c", w_addr, pc, 10); code = 98; break; }
		}
		// Address phases.
		const bool i_go = top->i_fetch, d_go = top->d_access, d_w = top->d_hwrite;
		const uint32_t i_a = top->i_haddr, d_a = top->d_haddr, d_s = top->d_hsize;
		if (bus) {
			if (pending && ready && !writes) { steps[waiting].value = lanes(top->d_hrdata, addr, 1u << size); waiting = -1; }
			if (d_go && ready && !finished) { fprintf(stderr, "an access without an instruction at cycle %llu%c", (unsigned long long)cyc, 10); code = 96; break; }
			if (finished) {
				const bool access = d_go && ready;
				steps.push_back({pc, (uint32_t)top->t_code, (bool)(top->t_jump || top->t_locked), access ? d_w ? 'w' : 'r' : '-', 1u << d_s, d_a, 0});
				if (access) waiting = (int)steps.size() - 1;
			}
			if (steps.size() > 4096) write_steps(bus, false);
		}
		top->clk = 1; top->eval();
		// Data phases that follow. Values that nobody asked for are junk on purpose.
		if (ready) {
			pending = d_go; writes = d_w; addr = d_a; size = d_s;
			const uint32_t most = sensor(d_a) ? slowest_sensor : slowest;
			left = d_go && device(d_a) && most ? junk() % (most + 1) : 0;
		} else --left;
		motor.tick(cyc + 1);
		top->d_wait = pending ? left != 0 : junk() & 1;
		top->i_hrdata = i_go ? rd32(i_a) : junk();
		uint32_t v = junk();
		if (pending && !writes && !left) {
			if (addr == 0x400a0004u) { v = motor.sensor(); motor.read(cyc + 1); }
			else if (addr == 0x400a0000u) v = rnd() & ~0x400u | (motor.there && !(rnd() & 1023) ? 0x400u : 0);
			else if (addr == 0xd0000004u) v = v & ~4u | (motor.button ? 4u : 0);
			else v = addr == 0xd0000010u || device(addr) ? rnd() : rd32(addr);
		}
		top->d_hrdata = v;
		top->clk = 0; top->eval();
	}
	if (trace) fclose(trace);
	if (bus) { write_steps(bus, false); fclose(bus); }
	top->final(); delete top;
	if (motor.there) {
		printf("%llu times the current went too high. Until the motor was off: %.1f cycles on average, %llu at most (cycle %llu)."
			" At most %llu cycles between two readings.%c", (unsigned long long)motor.events,
			motor.events ? (double)motor.sum / motor.events : 0.0, (unsigned long long)motor.slowest,
			(unsigned long long)motor.slowest_at, (unsigned long long)motor.slowest_read, 10);
		return code;
	}
	if (!ended && code == 0) { fprintf(stderr, "did not end in %llu cycles%c", (unsigned long long)max, 10); return 99; }
	return (int)code;
}
