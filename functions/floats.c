/* Uses each operation on floats once, so that the routines for them get linked: this processor has no instructions for floats. */
float fadd(float a, float b) { return a + b; }
float fsub(float a, float b) { return a - b; }
float fmul(float a, float b) { return a * b; }
float fdiv(float a, float b) { return a / b; }
int   flt(float a, float b) { return a < b; }
int   feq(float a, float b) { return a == b; }
int   f2i(float a) { return (int)a; }
unsigned f2u(float a) { return (unsigned)a; }
float i2f(int a) { return (float)a; }
float u2f(unsigned a) { return (float)a; }
