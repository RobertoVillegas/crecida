// El mismo esquema que engine/crecida.blood, escrito aparte y sin SIMD, en precisión doble.
// Sirve para dos cosas: comprobar que el motor da lo mismo y medir contra JavaScript.

export type Grid = {
  nx: number;
  ny: number;
  dx: number;
  z: Float64Array;
  h: Float64Array;
  qx: Float64Array;
  qy: Float64Array;
  k: Float64Array;
};

export function grid(nx: number, ny: number, dx: number, z: ArrayLike<number>): Grid {
  const n = nx * ny;
  const make = () => new Float64Array(n);
  return { nx, ny, dx, z: Float64Array.from({ length: n }, (_, c) => z[c]!), h: make(), qx: make(), qy: make(), k: make() };
}

const G = 9.81;
const DRY = 0.001;
const EDGE_SLOPE = 0.0002;

function face(za: number, ha: number, zb: number, hb: number, q: number, dt: number, dx: number, n2: number): number {
  const sa = za + ha;
  const sb = zb + hb;
  const d = Math.max(sa, sb) - Math.max(za, zb);
  if (d <= DRY) return 0;
  const next = (q - (G * d * dt * (sb - sa)) / dx) / (1 + (G * dt * n2 * Math.abs(q)) / (d * d * Math.cbrt(d)));
  const limit = d * Math.sqrt(G * d);
  return Math.max(-limit, Math.min(limit, next));
}

/** `sources`: pares (celda, m³/s). Regresa los pasos que dio. */
export function advance(g: Grid, sources: number[], manning: number, rain: number, seconds: number): number {
  const { nx, ny, dx, z, h, qx, qy, k } = g;
  const n = nx * ny;
  let left = seconds;
  let steps = 0;
  while (left > 0.0001) {
    let top = 0.05;
    for (let c = 0; c < n; c++) if (h[c]! > top) top = h[c]!;
    const dt = Math.min((0.7 * dx) / Math.sqrt(G * top), 20, left);
    const n2 = manning * manning;
    for (let c = 0; c < n; c++) {
      qx[c] = c % nx === nx - 1 ? 0 : face(z[c]!, h[c]!, z[c + 1]!, h[c + 1]!, qx[c]!, dt, dx, n2);
      qy[c] = c + nx >= n ? 0 : face(z[c]!, h[c]!, z[c + nx]!, h[c + nx]!, qy[c]!, dt, dx, n2);
    }
    const drain = (c: number) => {
      const d = h[c]!;
      if (d > DRY) h[c] = d - Math.min(d, (((d * Math.cbrt(d * d) * Math.sqrt(EDGE_SLOPE)) / manning) * dt) / dx);
    };
    for (let i = 0; i < nx; i++) drain(i);
    for (let j = 1; j < ny; j++) drain(j * nx + nx - 1);
    for (let c = 0; c < n; c++) {
      const west = c % nx ? qx[c - 1]! : 0;
      const north = c >= nx ? qy[c - nx]! : 0;
      const out = Math.max(qx[c]!, 0) + Math.max(qy[c]!, 0) + Math.max(-west, 0) + Math.max(-north, 0);
      k[c] = Math.min(1, (h[c]! * dx) / dt / Math.max(out, 1e-6));
    }
    for (let c = 0; c < n; c++) {
      if (qx[c]) qx[c]! *= qx[c]! > 0 ? k[c]! : k[c + 1]!;
      if (qy[c]) qy[c]! *= qy[c]! > 0 ? k[c]! : k[c + nx]!;
    }
    for (let c = 0; c < n; c++) {
      const west = c % nx ? qx[c - 1]! : 0;
      const north = c >= nx ? qy[c - nx]! : 0;
      h[c] = Math.max(h[c]! + (dt / dx) * (west - qx[c]! + north - qy[c]!), 0) + rain * dt;
    }
    for (let s = 0; s + 1 < sources.length; s += 2) h[sources[s]!]! += (sources[s + 1]! * dt) / (dx * dx);
    left -= dt;
    steps++;
  }
  return steps;
}
