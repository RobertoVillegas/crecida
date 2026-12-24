# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.4.*", "pillow==12.*", "pyproj==3.7.*"]
# ///
"""Arma el terreno de Villahermosa para la simulación.

    uv run scripts/terreno.py [carpeta-de-descargas]

Baja 20 hojas LiDAR de 5 m del INEGI (160 MB) y los cuerpos de agua de OpenStreetMap,
recorta 20.48 x 20.48 km y escribe en public/terreno/:

    relieve.bin   1024 x 1024 int16 LE, centímetros sobre el nivel del mar, celdas de 20 m
    agua.bin      1024 x 1024 uint8, 1 donde hay río o laguna permanente
    terreno.json  georreferencia y fuentes
"""

import json
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "terreno"
CACHE = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".cache" / "inegi"
INEGI = "https://www.inegi.org.mx/app/geo2/elevacionesmex"
SHEETS = """E15A89F2 E15A89F4 E15B81D1 E15B81D2 E15B81D3 E15B81D4 E15B81E1 E15B81E2 E15B81E3 E15B81E4
E15C19C2 E15C19C4 E15D11A1 E15D11A2 E15D11A3 E15D11A4 E15D11B1 E15D11B2 E15D11B3 E15D11B4""".split()

# UTM 15N, esquina noroeste del recorte.
WEST, NORTH, SIZE, CELL, SOURCE_CELL = 497_000, 1_999_000, 1024, 20, 5


def curl(*args: str) -> bytes:
    return subprocess.run(
        ["curl", "-fsSL", "-m", "300", "--retry", "5", "--retry-delay", "15", "--retry-all-errors", "-A", "Mozilla/5.0 (compatible; crecida-terreno/1.0)", *args], check=True, capture_output=True
    ).stdout


def sheet(key: str) -> tuple[np.ndarray, str]:
    path = CACHE / f"{key}_as.zip"
    meta = CACHE / f"{key}.json"
    if not meta.exists():
        meta.write_bytes(curl("-d", f"res=5&mod=T&cve={key}", f"{INEGI}/getF10KDescarga.do"))
    entry = next(e for e in json.loads(meta.read_text()) if e["cve_soft"] == "19")  # 19 = ASCII
    url = f"{entry['url_descarga']}_as.zip"
    if not path.exists():
        print("bajando", key)
        path.write_bytes(curl(url))
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".xyz"))
        return np.array(z.read(name).split(), dtype="f8").reshape(-1, 3), url


def fill(grid: np.ndarray) -> np.ndarray:
    """Tapa los huecos entre hojas con el promedio de sus vecinos."""
    grid = grid.copy()
    while (holes := np.isnan(grid)).any():
        pad = np.pad(grid, 1, constant_values=np.nan)
        around = np.stack([pad[1 + dy : pad.shape[0] - 1 + dy, 1 + dx : pad.shape[1] - 1 + dx]
                           for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx])
        n = (~np.isnan(around)).sum(0)
        mean = np.nansum(around, 0) / np.maximum(n, 1)
        grid[holes & (n > 0)] = mean[holes & (n > 0)]
    return grid


def relief() -> tuple[np.ndarray, list[str]]:
    side = SIZE * CELL // SOURCE_CELL
    grid, urls = np.full((side, side), np.nan, "f4"), []
    for key in SHEETS:
        points, url = sheet(key)
        urls.append(url)
        col = np.floor((points[:, 0] - WEST) / SOURCE_CELL).astype(int)
        row = np.floor((NORTH - points[:, 1]) / SOURCE_CELL).astype(int)
        ok = (col >= 0) & (col < side) & (row >= 0) & (row < side)
        grid[row[ok], col[ok]] = points[ok, 2]
    print(f"huecos: {np.isnan(grid).mean():.3%}")
    k = CELL // SOURCE_CELL
    return fill(grid).reshape(SIZE, k, SIZE, k).mean((1, 3)), urls


def water() -> tuple[np.ndarray, str]:
    path = CACHE / "agua.json"
    to_utm = Transformer.from_crs(4326, 32615, always_xy=True)
    to_deg = Transformer.from_crs(32615, 4326, always_xy=True)
    span = SIZE * CELL
    w, s = to_deg.transform(WEST, NORTH - span)
    e, n = to_deg.transform(WEST + span, NORTH)
    if not path.exists():
        box = f"({s:.4f},{w:.4f},{n:.4f},{e:.4f})"
        query = (f'[out:json][timeout:90];(way["natural"="water"]{box};relation["natural"="water"]{box};'
                 f'way["waterway"="riverbank"]{box};);out geom;')
        path.write_bytes(curl("--data-urlencode", f"data={query}", "https://overpass-api.de/api/interpreter"))
    data = json.loads(path.read_text())
    mask = Image.new("L", (SIZE, SIZE))
    draw = ImageDraw.Draw(mask)

    def pixels(geometry: list[dict]) -> list[tuple[float, float]]:
        xs, ys = to_utm.transform([p["lon"] for p in geometry], [p["lat"] for p in geometry])
        return [((x - WEST) / CELL, (NORTH - y) / CELL) for x, y in zip(xs, ys)]

    def rings(members: list[dict], role: str) -> list[list[dict]]:
        """Une los tramos de una relación hasta cerrar cada anillo."""
        parts = [list(m["geometry"]) for m in members if m["type"] == "way" and m["role"] == role]
        done = []
        while parts:
            ring = parts.pop()
            grew = True
            while grew and ring[0] != ring[-1]:
                grew = False
                for i, part in enumerate(parts):
                    if part[0] == ring[-1]: ring += part[1:]
                    elif part[-1] == ring[-1]: ring += part[-2::-1]
                    else: continue
                    parts.pop(i)
                    grew = True
                    break
            done.append(ring)
        return done

    for item in data["elements"]:
        if item["type"] == "way":
            draw.polygon(pixels(item["geometry"]), fill=1)
        else:
            for ring in rings(item["members"], "outer"): draw.polygon(pixels(ring), fill=1)
            for ring in rings(item["members"], "inner"): draw.polygon(pixels(ring), fill=0)
    return np.array(mask, "u1"), data["osm3s"]["timestamp_osm_base"]


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    z, urls = relief()
    mask, osm_date = water()
    (OUT / "relieve.bin").write_bytes(np.round(z * 100).astype("<i2").tobytes())
    (OUT / "agua.bin").write_bytes(mask.tobytes())
    (OUT / "terreno.json").write_text(json.dumps({
        "lugar": "Villahermosa, Tabasco", "lado": SIZE, "celda_m": CELL,
        "crs": "EPSG:32615", "oeste": WEST, "norte": NORTH,
        "relieve": {"fuente": "INEGI, Modelo Digital de Elevación de Alta Resolución LiDAR, tipo terreno, 5 m",
                    "vuelo": 2007, "hojas": urls},
        "agua": {"fuente": "© colaboradores de OpenStreetMap, ODbL", "fecha": osm_date},
    }, ensure_ascii=False, indent=2) + "\n")
    print(f"relieve {z.min():.2f} a {z.max():.2f} m, agua {mask.mean():.1%} del mapa")


main()
