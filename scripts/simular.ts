// Corre una crecida completa sin pantalla y compara el motor con la versión en TypeScript.
//   node scripts/simular.ts [periodo de retorno: 10, 25, 50 o 100]
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { DURATION, inlets, scenario, sources, YEARS, type Years } from "../src/model/scenario.ts";
import { Simulation } from "../src/model/simulation.ts";
import { coarsen } from "../src/model/terrain.ts";
import { advance, grid } from "../tests/reference.ts";

const root = new URL("../", import.meta.url);
const bytes = (path: string) => new Uint8Array(readFileSync(new URL(path, root))).buffer;
const years = Number(process.argv[2] ?? 10) as Years;
if (!YEARS.includes(years)) throw new Error(`El periodo de retorno debe ser ${YEARS.join(", ")}`);

const wasm = new WebAssembly.Module(bytes("engine/crecida.wasm"));
const terrain = coarsen(
  {
    side: 1024,
    cell: 20,
    relief: new Int16Array(bytes("public/terreno/relieve.bin")),
    water: new Uint8Array(bytes("public/terreno/agua.bin")),
    houses: new Uint8Array(bytes("public/terreno/edificios.bin")),
  },
  4,
);
const plan = scenario(years);

// 1. Mismos primeros pasos en los dos, con rugosidad pareja: la referencia no admite otra.
const MANNING = 0.04;
const HOURS = 12;
const even = { ...terrain, rough: new Float32Array(terrain.rough.length).fill(MANNING ** 2) };
const engine = new Simulation(wasm, even);
const slow = grid(even.side, even.side, even.cell, even.z);
const where = inlets(even);
let fastMs = 0;
let slowMs = 0;
for (let h = 0; h < HOURS; h++) {
  let start = performance.now();
  engine.advance(plan, 3600);
  fastMs += performance.now() - start;
  start = performance.now();
  advance(slow, sources(where, plan, h + 0.5), MANNING, 0, 3600);
  slowMs += performance.now() - start;
}
const depth = engine.copy("h");
let worst = 0;
for (let c = 0; c < depth.length; c++) worst = Math.max(worst, Math.abs(depth[c]! - slow.h[c]!));
console.log(`Primeras ${HOURS} h: Blood ${(fastMs / 1000).toFixed(2)} s, TypeScript ${(slowMs / 1000).toFixed(2)} s, ${(slowMs / fastMs).toFixed(1)} veces`);
console.log(`Diferencia máxima de profundidad: ${(worst * 1000).toFixed(1)} mm`);

// 2. La crecida completa, con la rugosidad de cada zona.
const simulation = new Simulation(wasm, terrain);
let top = simulation.stats;
const start = performance.now();
while (!simulation.done) {
  const now = simulation.advance(plan, 900);
  if (now.area > top.area) top = now;
}
const { entered, left, volume } = simulation.stats;
console.log(`${DURATION} h con celdas de ${terrain.cell} m en ${((performance.now() - start) / 1000).toFixed(1)} s`);
console.log(`Máximo: ${top.area.toFixed(0)} km² y ${top.houses} edificios con agua, a las ${top.hours.toFixed(0)} h`);
console.log(`Agua que falta o sobra: ${(((entered - left - volume) / entered) * 100).toFixed(4)} %`);
mkdirSync(new URL(".cache/", root), { recursive: true });
writeFileSync(new URL(`.cache/maximo-${years}.f32`, root), simulation.copy("peak"));
