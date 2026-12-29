// Prints the same fingerprints as `ontime table <part>`, from formal/cost.vh. The upper half of
// what the chip sees for a 16-bit instruction is whatever comes next, so it must not matter.
#include "Vtable_v.h"
#include "verilated.h"
#include <cstdio>
#include <cstdlib>
#include <cstdint>
double sc_time_stamp() { return 0; }
int main(int argc, char **argv) {
	Vtable_v t;
	uint64_t p = strtoull(argv[1], 0, 10);
	for (uint64_t i = 0; i < 4; ++i) {
		uint64_t lo = (p * 4 + i) << 22, h = 0;
		for (uint64_t k = lo; k < lo + (1u << 22); ++k) {
			t.c = (uint32_t)(4 * k + 3); t.eval();
			h = (h ^ t.answer) * 0x9E3779B97F4A7C15ull; h ^= h >> 29;
		}
		printf("%llu %llu\n", (unsigned long long)(p * 4 + i), (unsigned long long)h);
	}
	if (p == 0) for (uint32_t c = 0; c < 65536; ++c) if (c % 4 != 3) {
		t.c = c; t.eval(); uint64_t a = t.answer; uint32_t x = 0x12345678;
		for (int j = 0; j < 64; ++j) {
			x ^= x << 13; x ^= x >> 17; x ^= x << 5;
			t.c = c | (x << 16); t.eval();
			if (t.answer != a) { printf("upper half matters for %x\n", c); return 1; }
		}
		printf("%u %llu\n", c, (unsigned long long)a);
	}
}
