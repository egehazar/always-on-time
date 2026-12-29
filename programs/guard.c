// A whole program that never ends: the overcurrent monitor in step.h with the RP2350's own registers
// around it. In each round it reads the motor current, decides, switches the motor's PWM pin, and
// sends at most one byte of its status frame.

#define STEP static inline __attribute__((always_inline))
#include "step.h"

#define ADC_CS     (*(volatile uint32_t *)0x400a0000)
#define ADC_RESULT (*(volatile uint32_t *)0x400a0004)
#define UART_DR    (*(volatile uint32_t *)0x40070000)
#define UART_FR    (*(volatile uint32_t *)0x40070018)
#define GPIO_IN    (*(volatile uint32_t *)0xd0000004)
#define GPIO_OUT   (*(volatile uint32_t *)0xd0000010)

#define ADC_RUN    0x9          // switched on, one conversion after the other
#define ADC_ERROR  0x400        // some conversion since the last reset went wrong
#define UART_FULL  0x20
#define RESET_PIN  2
#define MOTOR_PIN  3

static struct state s;

__attribute__((noinline, noreturn))
void guard(void)
{
	struct sample in;
	struct actions out;
	uint8_t frame[8];
	uint32_t left = 0;                            // bytes of the frame that are still to be sent
	for (;;) {
		in.counts = ADC_RESULT;
		in.valid = !(ADC_CS & ADC_ERROR);         // read after the result, so no error slips through
		in.reset = GPIO_IN >> RESET_PIN & 1;
		step(&s, &in, &out);
		GPIO_OUT = (uint32_t)out.pwm_enable << MOTOR_PIN;
		if (in.reset)
			ADC_CS = ADC_RUN | ADC_ERROR;         // writing the bit clears it
		if (out.has_frame && !left) {
			__builtin_memcpy(frame, out.frame, 8);
			left = 8;
		}
		if (left && !(UART_FR & UART_FULL))
			UART_DR = frame[8 - left--];
	}
}

int main(void)
{
	s.offset = 2048; s.gain = 6 * 256; s.i_max = 9000;
	s.delta = ((s.i_max + 1) * 256 + s.gain - 1) / s.gain;
	s.mode = DISARMED;
	guard();
}
