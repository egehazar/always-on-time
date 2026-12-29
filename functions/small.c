// Small functions to try the finder on.
#include <stdint.h>
#include <stddef.h>

uint8_t xor_sum(const uint8_t *p, uint32_t n)
{
	uint8_t x = 0;
	for (uint32_t i = 0; i < n; ++i) x ^= p[i];
	return x;
}

uint32_t sum_words(const uint32_t *p, uint32_t n)
{
	uint32_t s = 0;
	while (n--) s += *p++;
	return s;
}

uint16_t crc16(const uint8_t *p, uint32_t n)          // the one that Modbus uses
{
	uint16_t c = 0xffff;
	for (uint32_t i = 0; i < n; ++i) {
		c ^= p[i];
		for (int k = 0; k < 8; ++k) c = c & 1 ? c >> 1 ^ 0xa001 : c >> 1;
	}
	return c;
}

void copy(uint8_t *d, const uint8_t *s, uint32_t n)
{
	while (n--) *d++ = *s++;
}

uint32_t largest(const uint32_t *p, uint32_t n)
{
	uint32_t m = 0;
	for (uint32_t i = 0; i < n; ++i) if (p[i] > m) m = p[i];
	return m;
}

void sort(uint16_t *a, uint32_t n)
{
	for (uint32_t i = 1; i < n; ++i) {
		uint16_t v = a[i]; uint32_t j = i;
		while (j > 0 && a[j - 1] > v) { a[j] = a[j - 1]; --j; }
		a[j] = v;
	}
}

static __attribute__((noinline)) int32_t clamp(int32_t x, int32_t low, int32_t high)
{
	return x < low ? low : x > high ? high : x;
}

struct pid { int32_t kp, ki, kd, sum, last; };
int32_t pid_step(struct pid *c, int32_t error)
{
	c->sum = clamp(c->sum + error, -100000, 100000);
	int32_t d = error - c->last; c->last = error;
	return clamp((c->kp * error + c->ki * c->sum + c->kd * d) >> 8, -4095, 4095);
}

int find_byte(const uint8_t *p, uint32_t n, uint8_t b)
{
	for (uint32_t i = 0; i < n; ++i) if (p[i] == b) return i;
	return -1;
}
