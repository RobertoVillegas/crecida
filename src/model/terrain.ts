/** Lo que deja scripts/terreno.py en public/terreno/. */
export type Survey = { side: number; cell: number; relief: Int16Array; water: Uint8Array; houses: Uint8Array };

/** La malla de la simulación: `side * side` celdas de `cell` metros, por renglones desde el noroeste. */
export type Terrain = {
  side: number;
  cell: number;
  /** Metros sobre el nivel del mar. */
  z: Float32Array;
  water: Uint8Array;
  houses: Float32Array;
  /** Rugosidad de Manning al cuadrado. */
  rough: Float32Array;
};

/**
 * Rugosidades que usa el estudio de Areu-Rangel et al. (2019) para esta misma ciudad:
 * cauce, campo y zona con edificios.
 */
export const MANNING = { water: 0.035, open: 0.12, urban: 0.2 };
/** Celdas de 20 m con edificio, de las que forman la celda grande, para contarla como ciudad. */
const URBAN_SHARE = 0.25;

/** Junta celdas de `factor * factor`: promedio del relieve, suma de edificios. */
export function coarsen({ side: from, cell, relief, water, houses }: Survey, factor: number): Terrain {
  const side = from / factor;
  const n = side * side;
  const out: Terrain = {
    side,
    cell: cell * factor,
    z: new Float32Array(n),
    water: new Uint8Array(n),
    houses: new Float32Array(n),
    rough: new Float32Array(n),
  };
  const parts = factor * factor;
  for (let row = 0; row < side; row++) {
    for (let col = 0; col < side; col++) {
      let height = 0;
      let wet = 0;
      let count = 0;
      let built = 0;
      for (let j = 0; j < factor; j++) {
        for (let i = 0; i < factor; i++) {
          const c = (row * factor + j) * from + col * factor + i;
          height += relief[c]!;
          wet += water[c]!;
          count += houses[c]!;
          if (houses[c]) built++;
        }
      }
      const c = row * side + col;
      out.z[c] = height / parts / 100;
      out.water[c] = wet * 2 >= parts ? 1 : 0;
      out.houses[c] = count;
      const manning = out.water[c] ? MANNING.water : built >= parts * URBAN_SHARE ? MANNING.urban : MANNING.open;
      out.rough[c] = manning * manning;
    }
  }
  return out;
}
