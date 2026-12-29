// node compare.mjs <bus record> <trace>: does the page's chip do what the simulated one did? The bus gives it the same
// numbers and the same waiting; then every address, every number and every cycle is compared.
import fs from "fs"; import vm from "vm"; import path from "path"; import url from "url";
const here = path.dirname(url.fileURLToPath(import.meta.url));
const box = { Math }; vm.createContext(box);
vm.runInContext(fs.readFileSync(here + "/program.js", "utf8") + fs.readFileSync(here + "/chip.js", "utf8") + ";this.chip = chip", box);
const bus = fs.readFileSync(process.argv[2], "latin1").split("\n").filter(Boolean).map(l => l.split(" "));
const trace = fs.readFileSync(process.argv[3], "latin1").split("\n", bus.length + 1).filter(Boolean).map(l => l.split(" "));
const n = Math.min(bus.length, trace.length - 1);
let i = 0, numbers = 0, earlier = 0, most = 0, shift = 0;
const same = (a, b, what) => { if (a !== b) { console.log("DIFFERENT at", i, what, a, b, bus[i].join(" ")); process.exit(1); } };
const world = {
  wait: a => +trace[i + 1][5],                          // what the next line says it kept everything waiting
  read: a => { same("r", bus[i][3], "a load"); same(a.toString(16), bus[i][5], "address"); numbers++; return parseInt(bus[i][6], 16); },
  write: (a, v) => { same("w", bus[i][3], "a store"); same(a.toString(16), bus[i][5], "address"); same(v % 2 ** (8 * bus[i][4]), parseInt(bus[i][6], 16), "number"); numbers++; } };
const c = box.chip("right", world, () => 0);
let gap = 0;
for (; i < n; i++) {
  c.step(); same((0x20080000 + c.at).toString(16), bus[i][0], "address of the instruction");
  const cycle = +trace[i][0]; if (!i) shift = c.finish - cycle;
  const late = c.finish - shift - cycle; if (late < gap) { console.log("TOO EARLY at", i, trace[i].join(" ")); process.exit(1); }
  if (late > gap) { earlier++; most = Math.max(most, late - gap); gap = late; }
}
console.log(`the same in ${n} instructions, ${numbers} numbers compared with devices; the chip was faster ${earlier} times, by ${most} at most`);
