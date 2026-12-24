# Crecida

Simulación de inundaciones en Villahermosa sobre el relieve LiDAR del INEGI, con el motor escrito en [Blood](https://blood-lang.org) y compilado a WebAssembly.

> **En construcción y sin interfaz.** Hoy hay motor, terreno y pruebas; falta la vista en 3D.
> Es divulgación, no pronóstico: no está calibrado con ninguna inundación real.

## Qué hay

| Ruta | Qué es |
| --- | --- |
| `engine/crecida.blood` | Aguas someras en 2D, esquema inercial local (Bates, Horritt y Fewtrell, 2010) |
| `engine/crecida_tests.blood` | Pruebas físicas: lago en reposo, conservación de masa, profundidad normal de Manning, simetría |
| `engine/crecida.wasm` | El motor compilado con Blood 0.0.21 |
| `tests/reference.ts` | El mismo esquema en TypeScript, para comparar resultados y velocidad |
| `scripts/terreno.py` | Arma el terreno desde el INEGI y OpenStreetMap |
| `public/terreno/` | 20.48 × 20.48 km en celdas de 20 m, listo para usar |

```sh
uv run scripts/terreno.py   # vuelve a armar el terreno; baja unos 160 MB
```

## Pendiente

- Elegir caudales y niveles iniciales de los ríos con datos de CONAGUA. Los de las mediciones fueron inventados.
- Mover la simulación a un worker y dibujarla en 3D.
- Volver a probar la descarga de OpenStreetMap: el servidor rechazó la última y se usó una copia guardada.

## Fuentes

- Relieve: INEGI, Modelo Digital de Elevación de Alta Resolución LiDAR, tipo terreno, 5 m (vuelo de 2007).
- Cuerpos de agua: © colaboradores de OpenStreetMap, [ODbL](https://opendatacommons.org/licenses/odbl/).
