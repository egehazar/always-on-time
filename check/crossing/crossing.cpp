// How long does a crossing between two clocks keep the processor waiting? The RP2350's current sensor (its
// ADC) has a clock of its own, 48 MHz, and the processor's is 150 MHz. How the chip crosses from one to the
// other isn't published. But its processor's designer has published such a crossing (the two .v files here,
// unchanged). This runs it at those speeds, for every position of the two clocks to each other, with reads
// and writes after random pauses, and prints how many of the processor's cycles an access takes.
#include "Vhazard3_apb_async_bridge.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
#include <map>

static uint64_t state = 88172645463325252ull;
static uint32_t rnd() { state ^= state << 13; state ^= state >> 7; state ^= state << 17; return (uint32_t)(state >> 16); }

int main() {
	const int fast = 48, slow = 150;            // the length of a cycle, in steps of 1/7200 of a microsecond
	std::map<int, long> seen;
	for (int phase = 0; phase < slow; ++phase) {
		auto *t = new Vhazard3_apb_async_bridge;
		t->clk_src = t->clk_dst = t->rst_n_src = t->rst_n_dst = 0;
		t->src_psel = t->src_penable = t->src_pwrite = 0; t->src_paddr = 4; t->src_pwdata = 0;
		t->dst_prdata = 7; t->dst_pready = 1; t->dst_pslverr = 0; t->eval();
		int pause = 20, cycles = 0, done = 0; bool busy = false;
		for (uint64_t now = 0; done < 1000; ++now) {
			const bool a = now % fast == 0, b = (now + phase) % slow == 0;
			if (now % fast == fast / 2) t->clk_src = 0;
			if ((now + phase) % slow == slow / 2) t->clk_dst = 0;
			if (a || b) {
				const bool ends = busy && t->src_penable && t->src_pready;
				if (a) t->clk_src = 1;
				if (b) t->clk_dst = 1;
				t->eval();
				if (now > 20u * slow) t->rst_n_src = t->rst_n_dst = 1;
				if (a && now > 25u * slow) {
					if (busy) {
						++cycles; t->src_penable = 1;
						if (ends) { ++seen[cycles]; ++done; busy = false; t->src_psel = t->src_penable = 0; pause = rnd() % 60; }
					} else if (pause) --pause;
					else { busy = true; cycles = 0; t->src_psel = 1; t->src_pwrite = rnd() & 1; t->src_pwdata = rnd(); }
				}
			}
			t->eval();
		}
		t->final(); delete t;
	}
	long all = 0; for (auto [c, n] : seen) all += n;
	printf("the designer's own crossing, 48 MHz seen from 150 MHz: %d to %d cycles for each of %ld accesses%c", seen.begin()->first, seen.rbegin()->first, all, 10);
}
