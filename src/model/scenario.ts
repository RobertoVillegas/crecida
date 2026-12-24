import type { Terrain } from "./terrain.ts";

export type RiverId = "carrizal" | "mezcalapa" | "pichucalco" | "sierra";
export type Years = 10 | 25 | 50 | 100;

export type River = {
  id: RiverId;
  name: string;
  /** Por dónde entra al mapa, como fracción del ancho y del alto. Sale del trazo en OpenStreetMap. */
  entry: [number, number];
  /** Horas que tarda en llegar el pico: el tiempo de concentración de su cuenca. */
  rise: number;
  /** Caudal máximo (m³/s) por periodo de retorno, uso de suelo de 2011 a 2013. */
  peak: Record<Years, number>;
};

/**
 * Tablas 3 y 4 de Areu-Rangel et al. (2019), Water 11(2), 304. Son estimaciones a partir de la
 * lluvia; los autores aclaran que no pudieron validarlas con datos históricos.
 */
export const RIVERS: River[] = [
  { id: "carrizal", name: "Carrizal", entry: [0, 571 / 1024], rise: 38.7, peak: { 10: 299, 25: 475, 50: 487, 100: 613 } },
  { id: "mezcalapa", name: "Viejo Mezcalapa", entry: [0, 957 / 1024], rise: 41.3, peak: { 10: 1211, 25: 1923, 50: 1973, 100: 2482 } },
  { id: "pichucalco", name: "Pichucalco", entry: [411 / 1024, 1], rise: 16.8, peak: { 10: 1895, 25: 3225, 50: 3319, 100: 4287 } },
  { id: "sierra", name: "De la Sierra", entry: [773 / 1024, 1], rise: 14.9, peak: { 10: 5044, 25: 8746, 50: 9008, 100: 11721 } },
];
export const YEARS: Years[] = [10, 25, 50, 100];

/** Caudales máximos de cada río (m³/s) y lluvia pareja (mm por día). */
export type Scenario = { peaks: Record<RiverId, number>; rain: number };

export const scenario = (years: Years): Scenario => ({
  peaks: Object.fromEntries(RIVERS.map((r) => [r.id, r.peak[years]])) as Record<RiverId, number>,
  rain: 0,
});

/** Lo que tarda en bajar frente a lo que tarda en subir, en el hidrograma triangular del SCS. */
const FALL = 1.67;
export const DURATION = Math.ceil(Math.max(...RIVERS.map((r) => r.rise)) * (1 + FALL));

/** Caudal a las `hours` de empezar: sube parejo hasta el pico y baja más despacio. */
export function flow(river: River, peak: number, hours: number): number {
  if (hours <= 0) return 0;
  if (hours <= river.rise) return (peak * hours) / river.rise;
  return Math.max(0, peak * (1 - (hours - river.rise) / (river.rise * FALL)));
}

/** Metros alrededor de la entrada donde se reparte el agua, y en cuántas celdas. */
const REACH = 800;
const SPREAD_AREA = 100_000;

/** Celdas por donde entra cada río: las más bajas junto a su entrada. */
export function inlets({ side, cell, z }: Terrain): Record<RiverId, number[]> {
  const reach = Math.round(REACH / cell);
  const count = Math.max(4, Math.round(SPREAD_AREA / cell ** 2));
  const entries = RIVERS.map(({ id, entry }) => {
    const col = Math.min(side - 2, Math.max(1, Math.round(entry[0] * side)));
    const row = Math.min(side - 2, Math.max(1, Math.round(entry[1] * side)));
    const near: number[] = [];
    for (let y = Math.max(1, row - reach); y <= Math.min(side - 2, row + reach); y++) {
      for (let x = Math.max(1, col - reach); x <= Math.min(side - 2, col + reach); x++) {
        if (Math.hypot(x - col, y - row) <= reach) near.push(y * side + x);
      }
    }
    return [id, near.toSorted((a, b) => z[a]! - z[b]!).slice(0, count)] as const;
  });
  return Object.fromEntries(entries) as Record<RiverId, number[]>;
}

/** Pares (celda, m³/s) para el motor. */
export function sources(where: Record<RiverId, number[]>, { peaks }: Scenario, hours: number): number[] {
  return RIVERS.flatMap((river) => {
    const q = flow(river, peaks[river.id], hours);
    const cells = where[river.id];
    return q > 0 ? cells.flatMap((c) => [c, q / cells.length]) : [];
  });
}
