// The world around the chip: a motor, a sensor for its current, two buttons and a serial line.
// A sample of ZERO means no current, and each count more or less stands for 6 mA; 1501 counts are just over 9 A.
const ZERO = 2048, LIMIT = 1501, AMPS = 0.006;
const tooHigh = counts => Math.abs((counts & 0xffff) - ZERO) >= LIMIT;

function world(w) {
  // w: counts(cycle), fails(cycle): the sensor's error bit is set, buttons(cycle), cleared(cycle): the program cleared it
  const log = [];
  const read = (a, t) => {
    if (a === 0x400a0004) { const v = w.counts(t); log.push({ t, what: "sample", v }); return v; }
    if (a === 0x400a0000) { const v = w.fails(t) ? 0x409 : 9; log.push({ t, what: "status", v }); return v; }
    if (a === 0xd0000004) { const v = w.buttons(t); log.push({ t, what: "buttons", v }); return v; }
    return Math.random() < 0.3 ? 0x20 : 0;                                      // the serial line is busy now and then
  };
  const write = (a, v, t) => {
    if (a === 0xd0000010) log.push({ t, what: "pin", on: v === 8 });
    else if (a === 0x400a0000 && v & 0x400) w.cleared?.(t);
  };
  // Every time, a device makes the chip wait: for any time that the proof allows. The sensor is the slowest.
  const longest = a => a >= 0xd0000000 ? 0 : a >>> 15 === 0x400a0000 >>> 15 ? 64 : 8;
  return { log, read, write, wait: a => Math.random() * (longest(a) + 1) | 0 };
}

// One try. The motor runs, and at a random moment something happens: the current gets too high, or the sensor
// fails, or somebody presses another button after the motor was switched off. `bad` is the first time that the
// program sets the pin to "on" although it must be off.
function attempt(version, kind = ["current", "sensor", "button"][Math.random() * 3 | 0]) {
  const R = (a, b) => a + Math.random() * (b - a) | 0, t0 = R(1800, 5500), pressed = R(180, 1800);
  const high = R(LIMIT, 2048) * (Math.random() < 0.5 ? -1 : 1);
  const s = { kind, jam: t0, off: null, bad: null, high };
  s.counts = t => ZERO + (kind === "current" ? t < t0 ? 500 : s.off === null || t < s.off ? high : 0
    : kind === "button" ? t < 1100 ? 500 : t < 1700 ? 2000 : 0 : 500);
  s.fails = t => kind === "sensor" && t >= t0;
  s.buttons = t => (t < 900 ? 4 : 0) | (kind === "button" && t >= t0 && t < t0 + pressed ? 2 : 0);
  const w = world(s), c = chip(version, w); s.log = w.log;
  let done = 0, sample = null, reset = false, on = false;
  while (c.finish < t0 + pressed + 2000) {
    c.step();
    for (; done < w.log.length; done++) {
      const e = w.log[done];
      if (e.what === "sample") sample = e;
      else if (e.what === "buttons") reset = (e.v >> 2 & 1) === 1;
      else if (e.what === "pin") {
        if (e.on && (!sample || tooHigh(sample.v) || s.fails(sample.t) || !on && !reset)) { s.bad = e.t; s.sample = sample; }
        if (!e.on && e.t >= t0 && s.off === null) s.off = e.t;
        on = e.on; e.reset = reset;
        if (s.bad !== null) { const end = e.t + 270; while (c.finish < end) c.step(); return s; }
      }
    }
    if (s.off !== null && version === "right" && kind !== "button") break;
  }
  return s;
}
