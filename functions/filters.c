/* Two filters of Arm's CMSIS-DSP library, each over a block of 32 samples. */
#include "dsp/filtering_functions.h"

float32_t samples[32], filtered[32], sections[10], sections_memory[8], taps[16], taps_memory[47];

/* two second-order sections, one after the other */
void biquad_block(void)
{
	arm_biquad_casd_df1_inst_f32 f = { 2, sections_memory, sections };
	arm_biquad_cascade_df1_f32(&f, samples, filtered, 32);
}

/* a filter with 16 coefficients */
void fir_block(void)
{
	arm_fir_instance_f32 f = { 16, taps_memory, taps };
	arm_fir_f32(&f, samples, filtered, 32);
}
