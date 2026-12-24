# Crecida

**¿Hasta dónde llegaría el agua si crecen los ríos de Villahermosa?** Una simulación sobre el relieve LiDAR del INEGI, con el motor escrito en [Blood](https://blood-lang.org) y compilado a WebAssembly.

> **En pausa y sin interfaz.** Funcionan el motor, el terreno y los escenarios. Falta la vista en 3D.
>
> **No es un pronóstico.** No está calibrada con ninguna inundación real. No la uses para decidir sobre tu casa, un terreno o una evacuación.

![Profundidad máxima simulada en Villahermosa: el agua cubre la planicie y rodea la parte alta de la ciudad](docs/crecida.webp)

Profundidad máxima en el escenario de 10 años, con celdas de 80 m. Azul más oscuro es más hondo, café son edificios y azul marino son ríos y lagunas.

## Qué entra

| Entrada | Fuente |
| --- | --- |
| Relieve de 20.48 × 20.48 km | INEGI, LiDAR tipo terreno de 5 m, vuelo de 2007 |
| Ríos, lagunas, calles y 217,573 edificios | OpenStreetMap y Overture Maps, versión 2026-12-16 |
| Caudal máximo de cuatro ríos a 10, 25, 50 y 100 años | [Areu-Rangel et al. (2019)](https://www.mdpi.com/2073-4441/11/2/304) |
| Rugosidad de cauce, campo y ciudad | El mismo estudio |
| Lluvia, bordos y canales | Opcionales |

## Qué sale

Por cada paso: profundidad en cada celda, superficie inundada, edificios con agua, y el volumen que entró, salió y quedó.

El escenario de 10 años da un máximo de **203 km² y 52,954 edificios** con más de 25 cm de agua.

**Ese resultado parece exagerado:** es casi la mitad del mapa para una crecida que no es rara. Posibles causas:

- Los caudales se estimaron a partir de la lluvia, y sus autores aclaran que no pudieron validarlos con datos históricos.
- Los picos de los cuatro ríos se simulan en una misma crecida.
- El relieve es de 2007 y no incluye obras posteriores.
- Con celdas de 80 m, los bordos angostos casi desaparecen.

## Qué tan confiable es el motor

Una cosa es resolver bien las ecuaciones y otra acertar en Villahermosa. Lo primero está probado, lo segundo no:

| Prueba | Resultado |
| --- | --- |
| Conservación del agua en 111 h simuladas | Falta o sobra menos de 0.0001 % |
| Profundidad normal de Manning, que tiene solución exacta | Dentro del 0.5 % |
| Un lago en reposo | No se mueve |
| Contra otra versión en TypeScript, 12 h con rugosidad pareja | Difieren menos de 1 mm |

## Comparativa de velocidad

Primeras 12 horas del escenario de 10 años, celdas de 80 m, Node 24 en una MacBook Pro M1 Pro. Una sola corrida:

| Motor | Tiempo |
| --- | --- |
| **Blood (WASM con SIMD)** | **1.3 s** |
| TypeScript, sin optimizar | 5.7 s |

La crecida completa, 111 horas, tarda 22 s.

## Cómo correrla

```sh
mise install
node scripts/simular.ts 10      # 10, 25, 50 o 100 años; compara y simula
uv run scripts/imagen.py 10     # dibuja la profundidad máxima
uv run scripts/terreno.py       # vuelve a armar el terreno; baja unos 160 MB
```

| Ruta | Qué es |
| --- | --- |
| `engine/` | Aguas someras en 2D, esquema inercial local (Bates, Horritt y Fewtrell, 2010), con sus pruebas y el WASM |
| `src/model/` | Terreno, ríos, escenarios y puente con el motor |
| `scripts/` | Preparar el terreno, simular y dibujar |
| `public/terreno/` | El terreno listo para usar |
| `tests/reference.ts` | El mismo esquema en TypeScript, para comparar |

Las pruebas del motor corren con `blood test` dentro de `engine/`, con Blood 0.0.21.

## Si se retoma

1. Comparar contra una inundación real, como la de 2007 o la de 2020, y ajustar caudales y rugosidad.
2. Probar celdas de 40 m, para que los bordos cuenten.
3. Mover la simulación a un worker y dibujarla en 3D.

## Fuentes

- Relieve: INEGI, Modelo Digital de Elevación de Alta Resolución LiDAR. Las hojas usadas están en `public/terreno/terreno.json`.
- Mapa: © colaboradores de OpenStreetMap y Overture Maps Foundation, [ODbL](https://opendatacommons.org/licenses/odbl/).
- Caudales: Areu-Rangel, O. S. et al. (2019), *Impact of Urban Growth and Changes in Land Use on River Flood Hazard in Villahermosa, Tabasco (Mexico)*, Water 11(2), 304.
