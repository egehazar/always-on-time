// Calls the decision in step.h with random inputs, in the simulator: to time one call of it.

#define STEP __attribute__((noinline))
#include "step.h"

#define EXIT  (*(volatile uint32_t *)0xd0000000)
#define PRINT (*(volatile uint32_t *)0xd0000004)
#define RANDOM (*(volatile uint32_t *)0xd0000010)

static struct state s;
static struct sample in;
static struct actions out;

int main(void)
{
	s.offset = 2048; s.gain = 6 * 256; s.i_max = 9000;
	s.delta = ((s.i_max + 1) * 256 + s.gain - 1) / s.gain;
	s.mode = DISARMED;
	for (uint32_t n = 0; n < ROUNDS; ++n) {
		uint32_t r = RANDOM;
		in.counts = (r & 0x70000) ? (2048 + (r & 1023) - 512) : (r & 0xffff);
		in.valid = (r >> 20 & 15) != 0;
		in.reset = (r >> 24 & 3) == 0;
		if ((r >> 27) == 0) s.tick = 63;
		step(&s, &in, &out);
	}
	PRINT = s.seq;
	EXIT = 0;
	for (;;) ;
}
