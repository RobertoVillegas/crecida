import { DURATION, inlets, sources, type RiverId, type Scenario } from "./scenario.ts";
import type { Terrain } from "./terrain.ts";

type Exports = {
  memory: WebAssembly.Memory;
  __wasm_call_ctors?: () => void;
  blood_alloc: (size: number, align: number) => number;
  crecida_advance: (...pointersAndLengths: number[]) => void;
  crecida_stroke: (...pointersAndLengths: number[]) => void;
};

export type Stats = { hours: number; volume: number; entered: number; left: number; area: number; houses: number };

/** Desde qué profundidad cuenta como inundado (m). */
export const FLOODED = 0.25;
/** El motor lee de 4 en 4: las mallas llevan 4 celdas de más. */
const PAD = 4;
const MAX_SOURCES = 1024;

type FloatName = "z0" | "z" | "rough" | "h" | "qx" | "qy" | "k" | "peak" | "houses" | "sources" | "params" | "line";
type Ref = { at: number; n: number };

/** Puente con engine/crecida.blood: guarda las mallas dentro de la memoria del WASM. */
export class Simulation {
  readonly terrain: Terrain;
  readonly #wasm: Exports;
  readonly #ref: Record<FloatName | "water" | "out", Ref>;
  readonly #inlets: Record<RiverId, number[]>;
  stats: Stats = { hours: 0, volume: 0, entered: 0, left: 0, area: 0, houses: 0 };

  constructor(module: WebAssembly.Module, terrain: Terrain) {
    this.terrain = terrain;
    this.#wasm = new WebAssembly.Instance(module, {}).exports as unknown as Exports;
    this.#wasm.__wasm_call_ctors?.();
    const n = terrain.side ** 2 + PAD;
    const floats = (count: number) => this.#alloc(count, 4);
    this.#ref = {
      z0: floats(n),
      z: floats(n),
      rough: floats(n),
      h: floats(n),
      qx: floats(n),
      qy: floats(n),
      k: floats(n),
      peak: floats(n),
      houses: floats(n),
      water: this.#alloc(n, 1),
      sources: floats(MAX_SOURCES),
      params: floats(8),
      line: floats(6),
      out: this.#alloc(6, 8),
    };
    this.#inlets = inlets(terrain);
    this.#floats("houses").set(terrain.houses);
    this.#floats("rough").set(terrain.rough);
    new Uint8Array(this.#wasm.memory.buffer, this.#ref.water.at, n).set(terrain.water);
    this.#floats("z0").set(terrain.z);
    this.reset(true);
  }

  #alloc(n: number, bytes: number): Ref {
    const at = this.#wasm.blood_alloc(n * bytes, 16) >>> 0;
    if (!at) throw new Error("No hay memoria suficiente para este detalle");
    return { at, n };
  }

  #floats(name: FloatName): Float32Array {
    const { at, n } = this.#ref[name];
    return new Float32Array(this.#wasm.memory.buffer, at, n);
  }

  /** Quita el agua. Con `ground`, también los bordos y canales dibujados. */
  reset(ground = false): void {
    for (const name of ["h", "qx", "qy", "peak"] as const) this.#floats(name).fill(0);
    if (ground) this.#floats("z").set(this.#floats("z0"));
    this.stats = { hours: 0, volume: 0, entered: 0, left: 0, area: 0, houses: 0 };
  }

  get done(): boolean {
    return this.stats.hours >= DURATION;
  }

  advance(plan: Scenario, seconds: number): Stats {
    const { side, cell } = this.terrain;
    const list = sources(this.#inlets, plan, this.stats.hours + seconds / 7200);
    this.#floats("sources").set(list);
    this.#floats("params").set([side, side, cell, plan.rain / 1000 / 86_400, seconds, FLOODED, 1]);
    const names = ["z", "rough", "h", "qx", "qy", "k", "peak", "water", "houses"] as const;
    const grids = names.flatMap((name) => [this.#ref[name].at, this.#ref[name].n]);
    const { sources: s, params, out } = this.#ref;
    this.#wasm.crecida_advance(...grids, s.at, list.length, params.at, 7, out.at, 6);
    const [, entered, left, volume, cells, houses] = new Float64Array(this.#wasm.memory.buffer, out.at, 6) as unknown as number[];
    const { stats } = this;
    this.stats = {
      hours: stats.hours + seconds / 3600,
      entered: stats.entered + entered!,
      left: stats.left + left!,
      volume: volume!,
      area: (cells! * cell ** 2) / 1e6,
      houses: houses!,
    };
    return this.stats;
  }

  /** Levanta un bordo (`level` positivo) o abre un canal (negativo). Las posiciones van en celdas. */
  stroke(ax: number, ay: number, bx: number, by: number, radius: number, level: number): void {
    const { z0, z, params, line } = this.#ref;
    this.#floats("params").set([this.terrain.side, this.terrain.side, this.terrain.cell]);
    this.#floats("line").set([ax, ay, bx, by, radius, level]);
    this.#wasm.crecida_stroke(z0.at, z0.n, z.at, z.n, params.at, 7, line.at, 6);
  }

  /** Copias, porque la memoria del WASM sigue cambiando. */
  copy(name: "z" | "h" | "peak"): Float32Array<ArrayBuffer> {
    return this.#floats(name).slice(0, this.terrain.side ** 2) as Float32Array<ArrayBuffer>;
  }
}
