// Prints the same fingerprints as `ontime table <part>`, from formal/cost.vh. The upper half of
// what the chip sees for a 16-bit instruction is whatever comes next, so it must not matter.
// On the way, it compares each answer with the one from antt/src/Instr.antt.
#include "Vtable_v.h"
#include "verilated.h"
#include <cstdio>
#include <cstdlib>
#include <cstdint>
double sc_time_stamp() { return 0; }

// The numbers in AnTT have no end. Here they have to stay below 2^64.
typedef uint64_t N;
static inline N plus(N a, N b) { N r; if (__builtin_add_overflow(a, b, &r)) abort(); return r; }
static inline N times(N a, N b) { N r; if (__builtin_mul_overflow(a, b, &r)) abort(); return r; }
static inline N minus(N a, N b) { return a > b ? a - b : 0; }
static inline N power(N a, N b) { N r = 1; while (b--) r = times(r, a); return r; }
#include "/b/table/instr.h"        // cpp.py wrote it

static inline uint64_t antt(N c) {
	if (!supported(c)) return 0;
	const N where = !jumps_by_register(c) && (always_jumps(c) || may_jump(c)) ? distance(c) % (N(1) << 32) : 0;
	return size(c) << 58 | N(jumps_by_register(c)) << 57 | N(accesses(c)) << 56 | where << 24 | N(may_jump(c) && backward(c)) << 23 | N(may_jump(c)) << 22
		| N(always_jumps(c)) << 21 | divides(c) << 16 | needs2(c) << 11 | needs1(c) << 6 | loads(c) << 1 | 1;
}

int main(int argc, char **argv) {
	Vtable_v t;
	auto ask = [&](uint32_t c) {
		t.c = c; t.eval();
		if (t.answer != antt(c)) { printf("Instr.antt says something else about %08x\n", c); exit(1); }
		return (uint64_t)t.answer;
	};
	uint64_t p = strtoull(argv[1], 0, 10);
	for (uint64_t i = 0; i < 4; ++i) {
		uint64_t lo = (p * 4 + i) << 22, h = 0;
		for (uint64_t k = lo; k < lo + (1u << 22); ++k) {
			h = (h ^ ask((uint32_t)(4 * k + 3))) * 0x9E3779B97F4A7C15ull; h ^= h >> 29;
		}
		printf("%llu %llu\n", (unsigned long long)(p * 4 + i), (unsigned long long)h);
	}
	if (p == 0) for (uint32_t c = 0; c < 65536; ++c) if (c % 4 != 3) {
		uint64_t a = ask(c); uint32_t x = 0x12345678;
		for (int j = 0; j < 64; ++j) {
			x ^= x << 13; x ^= x >> 17; x ^= x << 5;
			t.c = c | (x << 16); t.eval();
			if (t.answer != a) { printf("upper half matters for %x\n", c); return 1; }
		}
		printf("%u %llu\n", c, (unsigned long long)a);
	}
}
