/* One step of a motor's current control: from two measured currents and the rotor's angle to the voltages
   for the three phases. Every calculation is a function of Arm's CMSIS-DSP library, as it was published. */
#include "dsp/controller_functions.h"

struct { float32_t ia, ib, angle, id_wanted, iq_wanted; arm_pid_instance_f32 d, q; float32_t va, vb, vc; } motor;

void current_step(void)
{
	float32_t alpha, beta, s, c, id, iq, vd, vq;
	arm_clarke_f32(motor.ia, motor.ib, &alpha, &beta);
	arm_sin_cos_f32(motor.angle, &s, &c);
	arm_park_f32(alpha, beta, &id, &iq, s, c);
	vd = arm_pid_f32(&motor.d, motor.id_wanted - id);
	vq = arm_pid_f32(&motor.q, motor.iq_wanted - iq);
	arm_inv_park_f32(vd, vq, &alpha, &beta, s, c);
	arm_inv_clarke_f32(alpha, beta, &motor.va, &motor.vb);
	motor.vc = -motor.va - motor.vb;
}
