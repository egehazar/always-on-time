// Embedder's overcurrent monitor (rattled, poc/h5-monitor), the same logic line by line
// in C: trip/src/lib.rt, status/src/lib.rt and monitor/src/lib.rt with the promises left out.
// Used here to have realistic machine code to time. monitor.c calls it once per random input;
// guard.c is a whole program around it.

#include <stdint.h>
#include <stdbool.h>

#define ADC_MAX 4095

enum mode { DISARMED = 0, RUNNING = 1, TRIPPED = 2 };
enum cause { CLEAR = 0, OVERCURRENT = 1, INVALID_SAMPLE = 2 };

struct sample { uint16_t counts; uint8_t valid; uint8_t reset; };

struct state {
	uint16_t offset, gain;
	uint32_t i_max, delta;
	uint8_t mode, cause;
	uint16_t peak;
	uint8_t tick, seq;
};

struct actions { uint8_t pwm_enable, has_frame, frame[8]; };

STEP void step(struct state *s, const struct sample *in, struct actions *out)
{
	bool invalid = !in->valid || in->counts > ADC_MAX;
	uint16_t magnitude = in->counts >= s->offset ? in->counts - s->offset : s->offset - in->counts;
	if (invalid) {
		s->mode = TRIPPED;
		s->cause = INVALID_SAMPLE;
	} else if ((uint32_t)magnitude >= s->delta) {
		s->mode = TRIPPED;
		s->cause = OVERCURRENT;
	} else if (in->reset) {
		s->mode = RUNNING;
		s->cause = CLEAR;
	}
	uint16_t peak = s->peak;
	if (!invalid && magnitude > peak)
		peak = magnitude;
	if (s->tick == 63) {
		uint32_t ma = ((uint32_t)peak * s->gain) >> 8;
		uint16_t current = ma > 65535 ? 65535 : (uint16_t)ma;
		uint8_t low = current & 255, high = current >> 8;
		out->frame[0] = 0xa5;
		out->frame[1] = 1;
		out->frame[2] = s->mode;
		out->frame[3] = s->cause;
		out->frame[4] = low;
		out->frame[5] = high;
		out->frame[6] = s->seq;
		out->frame[7] = 0xa5 ^ 1 ^ s->mode ^ s->cause ^ low ^ high ^ s->seq;
#ifdef RARE   // a change that looks harmless: refresh the threshold with every 256th frame
		if (s->seq == 255)
			s->delta = ((s->i_max + 1) * 256 + s->gain - 1) / s->gain;
#endif
		s->peak = 0;
		s->tick = 0;
		s->seq++;
		out->has_frame = 1;
	} else {
		s->peak = peak;
		s->tick++;
		out->has_frame = 0;
	}
	out->pwm_enable = s->mode == RUNNING;
}
