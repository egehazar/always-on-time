/* A function in a program as Raspberry Pi's kit builds it: the program is in flash memory, where fetching an instruction
   can take long, and this one function is in fast memory of its own, SRAM8, because it's marked __scratch_x. */
#include <stdint.h>
#define __scratch_x(group) __attribute__((section(".scratch_x." group)))
#define __noinline __attribute__((noinline))

static uint32_t samples[16];
static volatile uint32_t next_sample;

/* The weighted mean of the last 16 samples. */
uint32_t __scratch_x("samples") __noinline weighted(uint32_t sample) {
	uint32_t i = next_sample; samples[i] = sample; next_sample = (i + 1) & 15;
	uint32_t weights[4] = { 1, 2, 3, 4 }, sum = 0;
	for (int k = 0; k < 16; k++) sum += samples[k] * weights[k & 3];
	return sum / 40;
}

int main(void) { for (;;) weighted(next_sample); }
