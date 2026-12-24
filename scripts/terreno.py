# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.4.*", "pillow==12.*", "pyproj==3.7.*", "shapely==2.1.*", "duckdb==1.5.*"]
# ///
"""Arma el terreno de Villahermosa para la simulación.

    uv run scripts/terreno.py [carpeta-de-descargas]

Baja 20 hojas LiDAR de 5 m del INEGI (160 MB), y agua, calles y edificios de Overture Maps.
Recorta 20.48 x 20.48 km y escribe en public/terreno/:

    relieve.bin     1024 x 1024 int16 LE, centímetros sobre el nivel del mar, celdas de 20 m
    agua.bin        1024 x 1024 uint8, 1 donde hay río o laguna permanente
    edificios.bin   1024 x 1024 uint8, edificios por celda
    mapa.webp       4096 x 4096, 5 m por pixel: rojo calles, verde edificios, azul agua
    terreno.json    georreferencia y fuentes
"""

import json
import subprocess
import sys
import zipfile
from pathlib import Path

import duckdb
import numpy as np
import shapely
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
MAP_CELL = 5
# Overture solo conserva las versiones recientes. Si ya no existe, pon la última.
RELEASE = "2026-12-16.0"
TO_UTM = Transformer.from_crs(4326, 32615, always_xy=True)
# Clase de calle: intensidad y grosor en pixeles.
ROADS = {
    "motorway": (255, 5), "trunk": (255, 5), "primary": (255, 4), "secondary": (210, 3),
    "tertiary": (170, 2), "residential": (90, 1), "unclassified": (90, 1),
}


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


def layer(name: str, select: str | None, path: str) -> list[tuple]:
    """Una capa de Overture dentro del recorte. Se guarda en la carpeta de descargas."""
    file = CACHE / f"{name}-{RELEASE}.parquet"
    db = duckdb.connect()
    if not file.exists():
        print("bajando", name)
        to_deg = Transformer.from_crs(32615, 4326, always_xy=True)
        w, s = to_deg.transform(WEST, NORTH - SIZE * CELL)
        e, n = to_deg.transform(WEST + SIZE * CELL, NORTH)
        db.execute("install httpfs; load httpfs; install spatial; load spatial; set s3_region='us-west-2'")
        db.execute(f"""copy (select {f'{select}, ' if select else ''}st_aswkb(geometry) shape
            from read_parquet('s3://overturemaps-us-west-2/release/{RELEASE}/{path}/*', hive_partitioning=1)
            where bbox.xmin < {e} and bbox.xmax > {w} and bbox.ymin < {n} and bbox.ymax > {s}) to '{file}'""")
    return db.execute(f"select * from '{file}'").fetchall()


def pixels(shape: bytes, scale: float) -> shapely.Geometry:
    """De grados a pixeles de la imagen."""
    def move(points: np.ndarray) -> np.ndarray:
        x, y = TO_UTM.transform(points[:, 0], points[:, 1])
        return np.column_stack([(x - WEST) / scale, (NORTH - y) / scale])
    return shapely.transform(shapely.from_wkb(bytes(shape)), move)


def paint(draw: ImageDraw.ImageDraw, shape: shapely.Geometry, value: int) -> None:
    for polygon in shapely.get_parts(shape):
        if polygon.geom_type != "Polygon": continue
        draw.polygon([tuple(p) for p in polygon.exterior.coords], fill=value)
        for hole in polygon.interiors: draw.polygon([tuple(p) for p in hole.coords], fill=0)


def city() -> tuple[np.ndarray, np.ndarray, Image.Image, int]:
    side = SIZE * CELL // MAP_CELL
    water, coarse = Image.new("L", (side, side)), Image.new("L", (SIZE, SIZE))
    # Las islas se pintan encima del agua que las rodea: primero lo más grande.
    shapes = sorted((shapely.from_wkb(bytes(r[-1])).area, r[-1]) for r in layer("agua", "subtype", "theme=base/type=water"))
    for _, shape in reversed(shapes):
        paint(ImageDraw.Draw(water), pixels(shape, MAP_CELL), 255)
        paint(ImageDraw.Draw(coarse), pixels(shape, CELL), 1)
    roads = Image.new("L", (side, side))
    draw = ImageDraw.Draw(roads)
    for kind, shape in layer("calles", "class", "theme=transportation/type=segment"):
        if kind not in ROADS: continue
        value, width = ROADS[kind]
        for line in shapely.get_parts(pixels(shape, MAP_CELL)):
            draw.line([tuple(p) for p in line.coords], fill=value, width=width, joint="curve")
    houses, count, total = Image.new("L", (side, side)), np.zeros((SIZE, SIZE), "u2"), 0
    draw = ImageDraw.Draw(houses)
    for (shape,) in layer("edificios", None, "theme=buildings/type=building"):
        shape = pixels(shape, MAP_CELL)
        paint(draw, shape, 255)
        x, y = (int(v * MAP_CELL // CELL) for v in shape.centroid.coords[0])
        if 0 <= x < SIZE and 0 <= y < SIZE:
            count[y, x] += 1
            total += 1
    return np.array(coarse, "u1"), np.minimum(count, 255).astype("u1"), Image.merge("RGB", (roads, houses, water)), total


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    z, urls = relief()
    water, houses, picture, total = city()
    (OUT / "relieve.bin").write_bytes(np.round(z * 100).astype("<i2").tobytes())
    (OUT / "agua.bin").write_bytes(water.tobytes())
    (OUT / "edificios.bin").write_bytes(houses.tobytes())
    picture.save(OUT / "mapa.webp", lossless=True, method=6)
    (OUT / "terreno.json").write_text(json.dumps({
        "lugar": "Villahermosa, Tabasco", "lado": SIZE, "celda_m": CELL, "edificios": total,
        "crs": "EPSG:32615", "oeste": WEST, "norte": NORTH,
        "relieve": {"fuente": "INEGI, Modelo Digital de Elevación de Alta Resolución LiDAR, tipo terreno, 5 m",
                    "vuelo": 2007, "hojas": urls},
        "mapa": {"fuente": "© colaboradores de OpenStreetMap y Overture Maps Foundation, ODbL", "version": RELEASE},
    }, ensure_ascii=False, indent=2) + "\n")
    print(f"relieve {z.min():.2f} a {z.max():.2f} m, agua {water.mean():.1%} del mapa, {total:,} edificios")


main()
