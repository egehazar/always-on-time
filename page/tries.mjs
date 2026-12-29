// node tries.mjs [how many]: the page's random tries, for the right program and the five with a mistake
import fs from "fs"; import vm from "vm"; import path from "path"; import url from "url";
const here = path.dirname(url.fileURLToPath(import.meta.url)), box = { Math }; vm.createContext(box);
vm.runInContext(["program.js", "chip.js", "world.js"].map(f => fs.readFileSync(path.join(here, f), "utf8")).join("\n") + ";this.attempt = attempt", box);
const n = +process.argv[2] || 10000;
for (const v of ["right", "late", "deaf", "button", "order", "forgets"]) {
  const r = Array.from({ length: n }, () => box.attempt(v)), of = k => r.filter(x => x.kind === k), t = r.filter(x => x.kind !== "button" && x.off !== null && !x.bad).map(x => x.off - x.jam);
  console.log(v.padEnd(8), "goes wrong in", r.filter(x => x.bad !== null).length, "of", n, "|", ["current", "sensor", "button"].map(k => k + " " + of(k).filter(x => x.bad !== null).length + "/" + of(k).length).join(", "), "| slowest", Math.max(...t));
}
