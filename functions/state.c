// Functions that keep something from one call to the next, as most firmware does. How long they take depends on
// what is in their variables, so the conditions in list.txt speak of these.
#include <stdint.h>

static uint16_t ring[16];
static uint32_t at, sum;

uint32_t average(uint16_t sample)
{
	sum = sum - ring[at] + sample;
	ring[at] = sample;
	at = (at + 1) % 16;
	return sum / 16;
}

struct queue { uint32_t head, tail; uint8_t data[64]; } port;

int put(struct queue *q, uint8_t x)
{
	uint32_t next = (q->head + 1) % 64;
	if (next == q->tail) return 0;
	q->data[q->head] = x;
	q->head = next;
	return 1;
}

static enum { OFF, WAIT, ON, FAULT } state;
static uint32_t since;
uint32_t faults;

int step(uint32_t now, int button, int current)
{
	switch (state) {
	case OFF: if (button) { state = WAIT; since = now; } break;
	case WAIT: if (!button) state = OFF; else if (now - since > 1000) state = ON; break;
	case ON: if (current > 5000) { state = FAULT; ++faults; } else if (!button) state = OFF; break;
	case FAULT: if (now - since > 100000 && !button) state = OFF; break;
	}
	return state;
}

uint8_t line[128];
uint16_t length;

uint8_t line_check(void)
{
	uint8_t c = 0;
	for (int i = 0; i < length; ++i) c ^= line[i];
	return c;
}

struct log { uint32_t used; int32_t value[32]; } history;

void insert(struct log *l, int32_t x)
{
	for (uint32_t i = l->used; i > 0; --i) l->value[i] = l->value[i - 1];
	l->value[0] = x;
	if (l->used < 31) ++l->used;
}
