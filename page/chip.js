// Carries out the controller's machine code, one instruction after the other: what each of them does and
// how long it takes stands in PROGRAMS, which program.py writes from the definitions that the proof uses.
// An instruction takes as long as the proved rule allows; the chip itself is now and then a cycle faster.
const DATA = 0x20081000;
const DOES = {
  add: (a, b) => (a + b) >>> 0, sub: (a, b) => (a - b) >>> 0, mul: (a, b) => Math.imul(a, b) >>> 0,
  and_: (a, b) => (a & b) >>> 0, xor_: (a, b) => (a ^ b) >>> 0, same: a => a,
  sll: (a, b) => (a << (b & 31)) >>> 0, srl: (a, b) => a >>> (b & 31), bext: (a, b) => (a >>> (b & 31)) & 1,
  sltu: (a, b) => a < b ? 1 : 0, minu: Math.min, maxu: Math.max, zext_b: a => a & 0xff, zext_h: a => a & 0xffff,
};
const TABLES = {};                                     // for each version, its instructions by address
for (const v in PROGRAMS) for (const [a, r] of Object.entries({ ...PROGRAMS.right, ...PROGRAMS[v] })) (TABLES[v] ??= [])[parseInt(a, 16)] = r;

function chip(version, bus, any = Math.random) {
  // `bus` is the world around it: wait(address), read(address, cycle), write(address, number, cycle)
  const program = TABLES[version], reg = new Array(32), memory = new Uint8Array(4096);
  for (let i = 0; i < 32; i++) reg[i] = i ? any() * 2 ** 32 >>> 0 : 0;      // anything may be there at the start
  for (let i = 0; i < 4096; i++) memory[i] = any() * 256;
  let at = 0, before = [0, 0, 0, 0, 1, 0], jumped = true, waited = 0;
  const me = { finish: 0, at: 0, step };
  function step() {
    const r = program[at];
    const [on, , needs1, needs2, , divides, kind] = r;
    me.at = at;
    me.finish += 1 + (before[1] && (before[1] === needs1 || before[1] === needs2) ? 1 : 0)
      + (before[4] === 1 || before[4] === 2 && jumped ? (on - at === 4 && at % 4 === 2 ? 2 : 1) : 0) + divides + waited;
    before = r; jumped = false; waited = 0;
    let to = on;
    if (kind === "=") {
      const a = r[9] === "r" ? reg[r[10]] : r[10], b = r[11] === "r" ? reg[r[12]] : r[12];
      if (r[7]) reg[r[7]] = DOES[r[8]](a, b);
    } else if (kind === "<") {
      const size = r[8], a = (reg[r[10]] + r[11]) >>> 0; let v = 0;
      if (a >= DATA && a + size <= DATA + 4096) for (let i = 0; i < size; i++) v += memory[a - DATA + i] * 2 ** (8 * i);
      else { waited = bus.wait(a); v = bus.read(a, me.finish + 1 + waited); }
      if (r[7]) reg[r[7]] = DOES[r[9]](v);
    } else if (kind === ">") {
      const size = r[7], a = (reg[r[8]] + r[9]) >>> 0, v = reg[r[10]];
      if (a >= DATA && a + size <= DATA + 4096) for (let i = 0; i < size; i++) memory[a - DATA + i] = v >>> (8 * i);
      else { waited = bus.wait(a); bus.write(a, v, me.finish + 2 + waited); }
    } else if (kind === "?") {
      const a = reg[r[9]], b = reg[r[10]];
      if ((r[7] === "eq" ? a === b : a < b) === !!r[8]) { jumped = true; to = r[11]; }
    } else { if (r[7]) reg[r[7]] = 0x20080000 + on; jumped = true; to = r[8]; }
    at = to;
    return r;
  }
  return me;
}
